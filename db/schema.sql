-- مخطط قاعدة البيانات الموحّد — منصة التدريب المالي (PostgreSQL 15+)
-- مسودة للمراجعة. الطبقات: 1 مشتركة، 2 شركة المتدرب، 3 تدريب، 4 أعمال.

BEGIN;

-- ========== 0. مستخدمون ومؤسسات ==========
CREATE TABLE orgs (
  id bigserial PRIMARY KEY,
  name text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('center','university','company')),
  plan_id bigint,
  seats int NOT NULL DEFAULT 0
);

CREATE TABLE users (
  id bigserial PRIMARY KEY,
  org_id bigint REFERENCES orgs(id),
  name text NOT NULL,
  email text NOT NULL UNIQUE,
  role text NOT NULL CHECK (role IN ('trainee','trainer','editor','admin')),
  created_at timestamptz NOT NULL DEFAULT now()
);

-- ========== 1. الطبقة المشتركة: القوالب ==========
CREATE TABLE sector_templates (
  id bigserial PRIMARY KEY,
  code text NOT NULL UNIQUE,            -- trade, contracting, medical, ...
  name text NOT NULL,
  description text,
  version int NOT NULL DEFAULT 1,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','review','published'))
);

CREATE TABLE template_accounts (
  template_id bigint NOT NULL REFERENCES sector_templates(id) ON DELETE CASCADE,
  code text NOT NULL,
  name text NOT NULL,
  type text NOT NULL CHECK (type IN ('asset','liability','equity','revenue','expense')),
  parent_code text,
  fs_item text, cf_item text, branch_cat text, exp_group text,
  behavior text,                         -- ثابت / متغير
  explanation text,                      -- لماذا هذا الحساب موجود
  effect_note text,                      -- أثره على القوائم
  PRIMARY KEY (template_id, code)
);

CREATE TABLE template_lists (
  template_id bigint NOT NULL REFERENCES sector_templates(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('fs_item','cf_item','branch_cat','exp_group')),
  name text NOT NULL,
  section text, role text, sort int NOT NULL DEFAULT 0,
  PRIMARY KEY (template_id, kind, name)
);

CREATE TABLE template_opening (
  template_id bigint NOT NULL REFERENCES sector_templates(id) ON DELETE CASCADE,
  account_code text NOT NULL,
  debit numeric(18,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
  credit numeric(18,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
  PRIMARY KEY (template_id, account_code)
);

CREATE TABLE template_masters (
  id bigserial PRIMARY KEY,
  template_id bigint NOT NULL REFERENCES sector_templates(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('customer','supplier','item','employee','branch','warehouse')),
  code text NOT NULL,
  name text NOT NULL,
  attrs jsonb NOT NULL DEFAULT '{}'
);

-- ========== 1ب. مكتبة الحالات ==========
CREATE TABLE cases (
  id bigserial PRIMARY KEY,
  code text NOT NULL UNIQUE,             -- TR-01, MD-04, ...
  sector text NOT NULL,                  -- shared أو رمز قالب
  grp text,                              -- مبيعات، مشتريات، ...
  level text NOT NULL CHECK (level IN ('beginner','intermediate','advanced')),
  title text,
  situation text NOT NULL,
  screen text NOT NULL,                  -- الشاشة المعيارية
  expert_note text,
  explanation text,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','review','published')),
  source text NOT NULL,
  license text NOT NULL,
  version int NOT NULL DEFAULT 1,
  updated_at timestamptz NOT NULL DEFAULT now(),
  -- لا نشر لحالة ترخيصها غير تجاري أو غير معروف
  CONSTRAINT publish_needs_commercial_license CHECK (
    status <> 'published' OR license IN ('original','cc0','cc-by','commercial'))
);

CREATE TABLE case_inputs (
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  field text NOT NULL, value text NOT NULL, hint text,
  PRIMARY KEY (case_id, field)
);

CREATE TABLE case_entries (
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  variant text NOT NULL DEFAULT 'main',  -- main أو alt1, alt2
  line_no int NOT NULL,
  account_code text NOT NULL,
  debit numeric(18,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
  credit numeric(18,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
  role text,                             -- tax / revenue / cogs ... للمقارنة المرنة
  PRIMARY KEY (case_id, variant, line_no),
  CHECK (NOT (debit > 0 AND credit > 0))
);

CREATE TABLE case_mistakes (
  id bigserial PRIMARY KEY,
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  pattern jsonb NOT NULL,                -- مثال: {"missing_role":"cogs"}
  hint text NOT NULL,
  effect_on_tb text
);

CREATE TABLE case_prereqs (
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  requires_case_id bigint NOT NULL REFERENCES cases(id),
  PRIMARY KEY (case_id, requires_case_id)
);

CREATE TABLE case_tags (
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  tag text NOT NULL,
  PRIMARY KEY (case_id, tag)
);

CREATE TABLE case_revisions (
  id bigserial PRIMARY KEY,
  case_id bigint NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  version int NOT NULL,
  changed_by bigint REFERENCES users(id),
  changed_at timestamptz NOT NULL DEFAULT now(),
  diff jsonb
);

-- ========== 2. طبقة شركة المتدرب ==========
CREATE TABLE companies (
  id bigserial PRIMARY KEY,
  owner_user_id bigint NOT NULL REFERENCES users(id),
  template_id bigint NOT NULL REFERENCES sector_templates(id),
  name text NOT NULL,
  mode text NOT NULL DEFAULT 'learn' CHECK (mode IN ('learn','test')),
  level text NOT NULL DEFAULT 'beginner' CHECK (level IN ('beginner','intermediate','advanced')),
  currency text NOT NULL DEFAULT 'USD',
  fiscal_start int NOT NULL DEFAULT 1 CHECK (fiscal_start BETWEEN 1 AND 12),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE accounts (
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  code text NOT NULL,
  name text NOT NULL,
  type text NOT NULL CHECK (type IN ('asset','liability','equity','revenue','expense')),
  parent_code text,
  fs_item text, cf_item text, branch_cat text, exp_group text, behavior text,
  active boolean NOT NULL DEFAULT true,
  PRIMARY KEY (company_id, code)
);

CREATE TABLE branches (
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  name text NOT NULL, region text, sort int NOT NULL DEFAULT 0,
  PRIMARY KEY (company_id, name)
);

CREATE TABLE parties (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('customer','supplier','employee','rep','other')),
  code text NOT NULL, name text NOT NULL,
  branch text, rep_id bigint REFERENCES parties(id),
  credit_limit numeric(18,2),
  UNIQUE (company_id, kind, code)
);

CREATE TABLE items (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  code text NOT NULL, name text NOT NULL, unit text,
  group_1 text, group_2 text,
  cost_method text NOT NULL DEFAULT 'avg' CHECK (cost_method IN ('avg','fifo')),
  barcode text,                          -- وهمي، يُولَّد تلقائيًا
  UNIQUE (company_id, code)
);

CREATE TABLE warehouses (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  name text NOT NULL, branch text
);

CREATE TABLE documents (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  doc_type text NOT NULL CHECK (doc_type IN (
    'sales_invoice','purchase_invoice','receipt','payment','sales_return','purchase_return',
    'stock_transfer','custody','payroll','asset','bank','cheque','manual_journal')),
  number text NOT NULL,
  doc_date date NOT NULL,
  party_id bigint REFERENCES parties(id),
  branch text, warehouse_id bigint REFERENCES warehouses(id),
  total numeric(18,2) NOT NULL DEFAULT 0,
  tax numeric(18,2) NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','posted','reversed')),
  case_id bigint REFERENCES cases(id),
  barcode text,
  UNIQUE (company_id, doc_type, number)
);

CREATE TABLE document_lines (
  document_id bigint NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  line_no int NOT NULL,
  item_id bigint REFERENCES items(id),
  qty numeric(18,4), price numeric(18,4), discount numeric(18,4) DEFAULT 0,
  tax_rate numeric(6,4) DEFAULT 0,
  account_code text, cost_center text,
  PRIMARY KEY (document_id, line_no)
);

CREATE TABLE journal_entries (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  entry_date date NOT NULL,
  document_id bigint REFERENCES documents(id),
  source text NOT NULL CHECK (source IN ('auto','manual')),
  memo text,
  reverses_entry_id bigint REFERENCES journal_entries(id),
  posted_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE journal_lines (
  entry_id bigint NOT NULL REFERENCES journal_entries(id) ON DELETE CASCADE,
  line_no int NOT NULL,
  company_id bigint NOT NULL,
  account_code text NOT NULL,
  debit numeric(18,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
  credit numeric(18,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
  branch text, cost_center text, party_id bigint REFERENCES parties(id), project text,
  PRIMARY KEY (entry_id, line_no),
  FOREIGN KEY (company_id, account_code) REFERENCES accounts(company_id, code),
  CHECK (NOT (debit > 0 AND credit > 0))
);

CREATE TABLE stock_moves (
  id bigserial PRIMARY KEY,
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  document_id bigint NOT NULL REFERENCES documents(id),
  item_id bigint NOT NULL REFERENCES items(id),
  warehouse_id bigint NOT NULL REFERENCES warehouses(id),
  qty numeric(18,4) NOT NULL,
  unit_cost numeric(18,4) NOT NULL,
  direction text NOT NULL CHECK (direction IN ('in','out'))
);

CREATE TABLE period_balances (
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  period char(7) NOT NULL,               -- YYYY-MM
  account_code text NOT NULL,
  opening_d numeric(18,2) NOT NULL DEFAULT 0, opening_c numeric(18,2) NOT NULL DEFAULT 0,
  move_d numeric(18,2) NOT NULL DEFAULT 0,    move_c numeric(18,2) NOT NULL DEFAULT 0,
  closing_d numeric(18,2) NOT NULL DEFAULT 0, closing_c numeric(18,2) NOT NULL DEFAULT 0,
  PRIMARY KEY (company_id, period, account_code)
);

CREATE TABLE branch_movements (
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  period char(7) NOT NULL, branch text NOT NULL, account_code text NOT NULL,
  amount numeric(18,2) NOT NULL,
  PRIMARY KEY (company_id, period, branch, account_code)
);

CREATE TABLE ageing_snapshots (
  company_id bigint NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
  period char(7) NOT NULL,
  party_id bigint NOT NULL REFERENCES parties(id),
  kind text NOT NULL CHECK (kind IN ('customer','supplier')),
  b0 numeric(18,2) DEFAULT 0, b1 numeric(18,2) DEFAULT 0, b2 numeric(18,2) DEFAULT 0,
  b3 numeric(18,2) DEFAULT 0, b4 numeric(18,2) DEFAULT 0,
  PRIMARY KEY (company_id, period, party_id, kind)
);

-- ========== 3. التدريب والتقييم ==========
CREATE TABLE attempts (
  id bigserial PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users(id),
  company_id bigint NOT NULL REFERENCES companies(id),
  case_id bigint NOT NULL REFERENCES cases(id),
  document_id bigint REFERENCES documents(id),
  started_at timestamptz NOT NULL DEFAULT now(),
  submitted_at timestamptz,
  result text CHECK (result IN ('correct','accepted_variant','wrong')),
  score numeric(5,2), hints_used int NOT NULL DEFAULT 0, seconds int
);

CREATE TABLE attempt_diffs (
  attempt_id bigint NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
  line_no int NOT NULL,
  expected jsonb, actual jsonb,
  mistake_id bigint REFERENCES case_mistakes(id),
  message text,
  PRIMARY KEY (attempt_id, line_no)
);

CREATE TABLE progress (
  user_id bigint NOT NULL REFERENCES users(id),
  sector text NOT NULL, level text NOT NULL,
  cases_done int NOT NULL DEFAULT 0, cases_correct int NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, sector, level)
);

CREATE TABLE tests (
  id bigserial PRIMARY KEY,
  org_id bigint REFERENCES orgs(id),
  title text NOT NULL, sector text NOT NULL, level text NOT NULL,
  case_ids bigint[] NOT NULL, time_limit_min int
);

CREATE TABLE test_runs (
  test_id bigint NOT NULL REFERENCES tests(id),
  user_id bigint NOT NULL REFERENCES users(id),
  score numeric(5,2), passed boolean, finished_at timestamptz,
  PRIMARY KEY (test_id, user_id, finished_at)
);

CREATE TABLE certificates (
  id bigserial PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users(id),
  sector text NOT NULL, level text NOT NULL,
  issued_at timestamptz NOT NULL DEFAULT now(),
  code text NOT NULL UNIQUE
);

-- ========== 4. الكورسات والأعمال ==========
CREATE TABLE courses (
  id bigserial PRIMARY KEY,
  title text NOT NULL,
  track text NOT NULL CHECK (track IN ('training','non_finance','theory')),
  level text, price numeric(10,2),
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','review','published'))
);

CREATE TABLE lessons (
  id bigserial PRIMARY KEY,
  course_id bigint NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  no int NOT NULL, title text NOT NULL, video_ref text, body text, duration_sec int,
  UNIQUE (course_id, no)
);

CREATE TABLE lesson_cases (
  lesson_id bigint NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  case_id bigint NOT NULL REFERENCES cases(id),
  kind text NOT NULL DEFAULT 'practice' CHECK (kind IN ('practice','quiz')),
  PRIMARY KEY (lesson_id, case_id)
);

CREATE TABLE lesson_reports (
  lesson_id bigint NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  report_code text NOT NULL, question text,
  PRIMARY KEY (lesson_id, report_code)
);

CREATE TABLE enrollments (
  user_id bigint NOT NULL REFERENCES users(id),
  course_id bigint NOT NULL REFERENCES courses(id),
  progress numeric(5,2) NOT NULL DEFAULT 0, completed_at timestamptz,
  PRIMARY KEY (user_id, course_id)
);

CREATE TABLE plans (
  id bigserial PRIMARY KEY,
  name text NOT NULL, price numeric(10,2) NOT NULL,
  period text NOT NULL CHECK (period IN ('monthly','yearly')),
  limits jsonb NOT NULL DEFAULT '{}'
);
ALTER TABLE orgs ADD FOREIGN KEY (plan_id) REFERENCES plans(id);

CREATE TABLE subscriptions (
  id bigserial PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users(id),
  plan_id bigint NOT NULL REFERENCES plans(id),
  status text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(),
  renews_at timestamptz, provider_ref text       -- مرجع المزوّد فقط، لا بيانات بطاقات
);

CREATE TABLE payments (
  id bigserial PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users(id),
  amount numeric(10,2) NOT NULL, currency text NOT NULL,
  provider text NOT NULL, status text NOT NULL, paid_at timestamptz
);

CREATE TABLE entitlements (
  user_id bigint NOT NULL REFERENCES users(id),
  kind text NOT NULL CHECK (kind IN ('course','plan','sector')),
  ref_id bigint NOT NULL, valid_until timestamptz,
  PRIMARY KEY (user_id, kind, ref_id)
);

-- ========== قواعد السلامة ==========
-- 1) توازن القيد عند الترحيل
CREATE FUNCTION check_entry_balanced() RETURNS trigger AS $$
DECLARE d numeric; c numeric;
BEGIN
  SELECT COALESCE(SUM(debit),0), COALESCE(SUM(credit),0) INTO d, c
  FROM journal_lines WHERE entry_id = NEW.entry_id;
  IF d <> c THEN
    RAISE EXCEPTION 'قيد غير متوازن: مدين % دائن %', d, c;
  END IF;
  RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER journal_lines_balanced
  AFTER INSERT OR UPDATE ON journal_lines
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION check_entry_balanced();

-- 2) القيد المرحَّل لا يُعدَّل ولا يُحذف (يُعكس بقيد معاكس)
CREATE FUNCTION block_posted_change() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'القيد المرحّل لا يُعدَّل ولا يُحذف؛ استخدم قيدًا معاكسًا';
END $$ LANGUAGE plpgsql;

CREATE TRIGGER journal_entries_immutable
  BEFORE UPDATE OR DELETE ON journal_entries
  FOR EACH ROW EXECUTE FUNCTION block_posted_change();

-- ========== فهارس ==========
CREATE INDEX journal_lines_account ON journal_lines (company_id, account_code, entry_id);
CREATE INDEX journal_entries_date  ON journal_entries (company_id, entry_date);
CREATE INDEX attempts_user_case    ON attempts (user_id, case_id);
CREATE INDEX cases_pick            ON cases (sector, level, status);

-- ========== عزل الشركات (Row Level Security) ==========
-- يُضبط في كل اتصال: SET app.user_id = '...'
ALTER TABLE companies        ENABLE ROW LEVEL SECURITY;
ALTER TABLE accounts         ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents        ENABLE ROW LEVEL SECURITY;
ALTER TABLE journal_entries  ENABLE ROW LEVEL SECURITY;
ALTER TABLE journal_lines    ENABLE ROW LEVEL SECURITY;
ALTER TABLE period_balances  ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_company ON companies
  USING (owner_user_id = current_setting('app.user_id')::bigint);
CREATE POLICY own_accounts ON accounts
  USING (company_id IN (SELECT id FROM companies
         WHERE owner_user_id = current_setting('app.user_id')::bigint));
CREATE POLICY own_documents ON documents
  USING (company_id IN (SELECT id FROM companies
         WHERE owner_user_id = current_setting('app.user_id')::bigint));
CREATE POLICY own_entries ON journal_entries
  USING (company_id IN (SELECT id FROM companies
         WHERE owner_user_id = current_setting('app.user_id')::bigint));
CREATE POLICY own_lines ON journal_lines
  USING (company_id IN (SELECT id FROM companies
         WHERE owner_user_id = current_setting('app.user_id')::bigint));
CREATE POLICY own_balances ON period_balances
  USING (company_id IN (SELECT id FROM companies
         WHERE owner_user_id = current_setting('app.user_id')::bigint));

COMMIT;
