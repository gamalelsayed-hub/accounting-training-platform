PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,name TEXT NOT NULL,pw_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'trainee' CHECK(role IN('trainee','admin')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY,owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,name TEXT NOT NULL,template TEXT NOT NULL,country TEXT NOT NULL,currency TEXT NOT NULL,
 valuation_method TEXT NOT NULL DEFAULT 'wac' CHECK(valuation_method IN('wac','fifo')),
 negative_stock TEXT NOT NULL DEFAULT 'block' CHECK(negative_stock IN('block')),
 exam_mode INTEGER NOT NULL DEFAULT 0 CHECK(exam_mode IN(0,1)),allow_manual_control INTEGER NOT NULL DEFAULT 0 CHECK(allow_manual_control IN(0,1)),
 default_tax_code TEXT,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_company_owner ON companies(owner_user_id);
CREATE TABLE IF NOT EXISTS tax_templates(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,rate TEXT NOT NULL,output_account TEXT,input_account TEXT,active INTEGER NOT NULL DEFAULT 1,PRIMARY KEY(company_id,code));
CREATE TABLE IF NOT EXISTS accounts(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,is_control INTEGER NOT NULL DEFAULT 0,unapproved INTEGER NOT NULL DEFAULT 0 CHECK(unapproved IN(0,1)),PRIMARY KEY(company_id,code));
CREATE TABLE IF NOT EXISTS branches(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,UNIQUE(company_id,code),UNIQUE(company_id,id));
CREATE TABLE IF NOT EXISTS warehouses(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,branch_id INTEGER NOT NULL,code TEXT NOT NULL,name TEXT NOT NULL,stock_account TEXT,UNIQUE(company_id,code),UNIQUE(company_id,id),UNIQUE(company_id,id,branch_id),FOREIGN KEY(company_id,branch_id) REFERENCES branches(company_id,id));
CREATE TABLE IF NOT EXISTS parties(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,kind TEXT NOT NULL CHECK(kind IN('customer','supplier')),code TEXT NOT NULL,name TEXT NOT NULL,city TEXT,opening TEXT NOT NULL DEFAULT '0',UNIQUE(company_id,code),UNIQUE(company_id,id));
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,price TEXT NOT NULL,UNIQUE(company_id,code),UNIQUE(company_id,id));
-- الرصيد الافتتاحي طبقة تكلفة: لا توجد تكلفة نهائية ثابتة للصنف
CREATE TABLE IF NOT EXISTS opening_stock(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,warehouse_id INTEGER NOT NULL,item_id INTEGER NOT NULL,qty TEXT NOT NULL,unit_cost TEXT NOT NULL,PRIMARY KEY(company_id,warehouse_id,item_id),FOREIGN KEY(company_id,warehouse_id) REFERENCES warehouses(company_id,id),FOREIGN KEY(company_id,item_id) REFERENCES items(company_id,id));
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY,company_id INTEGER,user_id INTEGER,action TEXT NOT NULL,detail TEXT,ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);

-- ===== المرحلة 2: محرك المحاسبة =====
CREATE TABLE IF NOT EXISTS fiscal_periods(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,start_date TEXT NOT NULL,end_date TEXT NOT NULL,closed INTEGER NOT NULL DEFAULT 0 CHECK(closed IN(0,1)),PRIMARY KEY(company_id,code));
CREATE TABLE IF NOT EXISTS doc_series(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,prefix TEXT NOT NULL,year INTEGER NOT NULL,last_no INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(company_id,prefix,year));
CREATE TABLE IF NOT EXISTS reset_guard(company_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS journal_entries(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,entry_no TEXT NOT NULL,entry_date TEXT NOT NULL,memo TEXT,
 status TEXT NOT NULL DEFAULT 'posting' CHECK(status IN('posting','posted','reversed')),
 source_type TEXT,source_id INTEGER,reverses_id INTEGER,reversed_by_id INTEGER,created_by INTEGER REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id,entry_no),UNIQUE(company_id,id),
 FOREIGN KEY(company_id,reverses_id) REFERENCES journal_entries(company_id,id),
 FOREIGN KEY(company_id,reversed_by_id) REFERENCES journal_entries(company_id,id));
CREATE INDEX IF NOT EXISTS ix_je_date ON journal_entries(company_id,entry_date);
-- المبالغ بوحدات صغرى صحيحة (هللة) فلا أخطاء كسور عشرية
CREATE TABLE IF NOT EXISTS journal_lines(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,entry_id INTEGER NOT NULL,line_no INTEGER NOT NULL,account_code TEXT NOT NULL,
 debit INTEGER NOT NULL DEFAULT 0 CHECK(debit>=0),credit INTEGER NOT NULL DEFAULT 0 CHECK(credit>=0),
 party_id INTEGER,branch_id INTEGER,warehouse_id INTEGER,memo TEXT,
 CHECK((debit>0)<>(credit>0)),UNIQUE(entry_id,line_no),
 FOREIGN KEY(company_id,entry_id) REFERENCES journal_entries(company_id,id),
 FOREIGN KEY(company_id,account_code) REFERENCES accounts(company_id,code),
 FOREIGN KEY(company_id,party_id) REFERENCES parties(company_id,id),
 FOREIGN KEY(company_id,branch_id) REFERENCES branches(company_id,id),
 FOREIGN KEY(company_id,warehouse_id) REFERENCES warehouses(company_id,id));
CREATE INDEX IF NOT EXISTS ix_jl_acct ON journal_lines(company_id,account_code);

CREATE TRIGGER IF NOT EXISTS jl_ins_only_posting BEFORE INSERT ON journal_lines
BEGIN SELECT RAISE(ABORT,'لا يمكن إضافة سطور إلى قيد مرحّل') WHERE (SELECT status FROM journal_entries WHERE id=NEW.entry_id)<>'posting'; END;
CREATE TRIGGER IF NOT EXISTS jl_no_update BEFORE UPDATE ON journal_lines BEGIN SELECT RAISE(ABORT,'سطور القيد غير قابلة للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS jl_no_delete BEFORE DELETE ON journal_lines
BEGIN SELECT RAISE(ABORT,'سطور القيد غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
CREATE TRIGGER IF NOT EXISTS je_no_delete BEFORE DELETE ON journal_entries
BEGIN SELECT RAISE(ABORT,'القيود غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
-- الترحيل: التوازن والفترة المفتوحة وعدد السطور تُفرض في قاعدة البيانات نفسها
CREATE TRIGGER IF NOT EXISTS je_post_check BEFORE UPDATE OF status ON journal_entries WHEN OLD.status='posting' AND NEW.status='posted'
BEGIN
 SELECT RAISE(ABORT,'القيد يحتاج سطرين على الأقل') WHERE (SELECT count(*) FROM journal_lines WHERE entry_id=OLD.id)<2;
 SELECT RAISE(ABORT,'القيد غير متوازن') WHERE (SELECT sum(debit)-sum(credit) FROM journal_lines WHERE entry_id=OLD.id)<>0;
 SELECT RAISE(ABORT,'لا توجد فترة محاسبية مفتوحة لهذا التاريخ') WHERE NOT EXISTS(SELECT 1 FROM fiscal_periods WHERE company_id=OLD.company_id AND closed=0 AND OLD.entry_date BETWEEN start_date AND end_date);
 -- القيد العكسي: الأصل مرحّل وليس عكسياً، وسطوره مرآة دقيقة لسطور الأصل (حساب، طرف، فرع، مستودع، ومبلغ معكوس)
 SELECT RAISE(ABORT,'القيد العكسي يشير إلى قيد غير مرحّل أو إلى قيد عكسي') WHERE OLD.reverses_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM journal_entries o WHERE o.company_id=OLD.company_id AND o.id=OLD.reverses_id AND o.status='posted' AND o.reverses_id IS NULL);
 SELECT RAISE(ABORT,'سطور القيد العكسي ليست مرآة سطور الأصل') WHERE OLD.reverses_id IS NOT NULL AND (
   (SELECT count(*) FROM journal_lines WHERE entry_id=OLD.id)<>(SELECT count(*) FROM journal_lines WHERE entry_id=OLD.reverses_id)
   OR EXISTS(SELECT 1 FROM journal_lines o WHERE o.entry_id=OLD.reverses_id AND NOT EXISTS(SELECT 1 FROM journal_lines r WHERE r.entry_id=OLD.id AND r.line_no=o.line_no AND r.account_code=o.account_code AND r.debit=o.credit AND r.credit=o.debit AND r.party_id IS o.party_id AND r.branch_id IS o.branch_id AND r.warehouse_id IS o.warehouse_id)));
END;
CREATE UNIQUE INDEX IF NOT EXISTS ux_je_one_reversal ON journal_entries(company_id,reverses_id) WHERE reverses_id IS NOT NULL;
CREATE TRIGGER IF NOT EXISTS je_mark_reversed BEFORE UPDATE OF status ON journal_entries WHEN OLD.status='posted' AND NEW.status='reversed'
BEGIN
 SELECT RAISE(ABORT,'القيد لا يُلغى إلا بقيد عكسي مرحّل يشير إليه') WHERE NOT EXISTS(SELECT 1 FROM journal_entries r WHERE r.company_id=OLD.company_id AND r.id=NEW.reversed_by_id AND r.reverses_id=OLD.id AND r.status='posted');
 SELECT RAISE(ABORT,'لا يُلغى قيد عكسي') WHERE OLD.reverses_id IS NOT NULL;
END;
CREATE TRIGGER IF NOT EXISTS je_immutable BEFORE UPDATE ON journal_entries WHEN NOT(OLD.status='posting' AND NEW.status='posted') AND NOT(OLD.status='posted' AND NEW.status='reversed' AND NEW.reversed_by_id IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'القيد المرحّل غير قابل للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS je_fields_frozen BEFORE UPDATE ON journal_entries WHEN NEW.entry_no<>OLD.entry_no OR NEW.entry_date<>OLD.entry_date OR NEW.company_id<>OLD.company_id OR IFNULL(NEW.memo,'')<>IFNULL(OLD.memo,'') OR IFNULL(NEW.source_type,'')<>IFNULL(OLD.source_type,'') OR IFNULL(NEW.source_id,-1)<>IFNULL(OLD.source_id,-1) OR IFNULL(NEW.reverses_id,-1)<>IFNULL(OLD.reverses_id,-1) OR IFNULL(NEW.created_by,-1)<>IFNULL(OLD.created_by,-1)
BEGIN SELECT RAISE(ABORT,'بيانات القيد غير قابلة للتعديل'); END;

-- ===== المرحلة 3: المخزون والتقييم =====
CREATE TABLE IF NOT EXISTS account_roles(company_id INTEGER NOT NULL,role TEXT NOT NULL,account_code TEXT NOT NULL,PRIMARY KEY(company_id,role),FOREIGN KEY(company_id,account_code) REFERENCES accounts(company_id,code));
CREATE TABLE IF NOT EXISTS documents(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,doc_type TEXT NOT NULL,doc_no TEXT NOT NULL,doc_date TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN('submitted','cancelled')),memo TEXT,data TEXT,journal_entry_id INTEGER,cancelled_on TEXT,created_by INTEGER REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id,doc_no),UNIQUE(company_id,id),FOREIGN KEY(company_id,journal_entry_id) REFERENCES journal_entries(company_id,id));
CREATE TRIGGER IF NOT EXISTS doc_frozen BEFORE UPDATE ON documents WHEN NEW.company_id<>OLD.company_id OR NEW.doc_no<>OLD.doc_no OR NEW.doc_date<>OLD.doc_date OR IFNULL(NEW.data,'')<>IFNULL(OLD.data,'')
 OR (NEW.status<>OLD.status AND NOT(OLD.status='submitted' AND NEW.status='cancelled')) OR (OLD.journal_entry_id IS NOT NULL AND NEW.journal_entry_id IS NOT OLD.journal_entry_id)
 OR (OLD.cancelled_on IS NOT NULL AND NEW.cancelled_on IS NOT OLD.cancelled_on) OR (NEW.cancelled_on IS NOT NULL AND NEW.status<>'cancelled') OR (NEW.cancelled_on < OLD.doc_date)
BEGIN SELECT RAISE(ABORT,'المستند المرحّل غير قابل للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS doc_no_delete BEFORE DELETE ON documents BEGIN SELECT RAISE(ABORT,'المستندات غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
-- الكمية بالألف (3 خانات) والقيمة بالوحدة الصغرى؛ أعداد صحيحة فلا انجراف عشري
CREATE TABLE IF NOT EXISTS stock_moves(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,warehouse_id INTEGER NOT NULL,branch_id INTEGER NOT NULL,item_id INTEGER NOT NULL,move_date TEXT NOT NULL,
 voucher_type TEXT NOT NULL,voucher_id INTEGER NOT NULL,qty INTEGER NOT NULL CHECK(qty<>0),value INTEGER NOT NULL,bal_qty INTEGER NOT NULL,bal_value INTEGER NOT NULL,reverses_id INTEGER,UNIQUE(company_id,id),
 FOREIGN KEY(company_id,warehouse_id,branch_id) REFERENCES warehouses(company_id,id,branch_id),FOREIGN KEY(company_id,item_id) REFERENCES items(company_id,id),FOREIGN KEY(company_id,reverses_id) REFERENCES stock_moves(company_id,id));
CREATE INDEX IF NOT EXISTS ix_sm ON stock_moves(company_id,warehouse_id,item_id,id);
CREATE TRIGGER IF NOT EXISTS sm_no_update BEFORE UPDATE ON stock_moves BEGIN SELECT RAISE(ABORT,'حركات المخزون غير قابلة للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS sm_no_delete BEFORE DELETE ON stock_moves BEGIN SELECT RAISE(ABORT,'حركات المخزون غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
CREATE TABLE IF NOT EXISTS stock_bin(company_id INTEGER NOT NULL,warehouse_id INTEGER NOT NULL,item_id INTEGER NOT NULL,qty INTEGER NOT NULL,value INTEGER NOT NULL,last_rate TEXT,
 PRIMARY KEY(company_id,warehouse_id,item_id),FOREIGN KEY(company_id,warehouse_id) REFERENCES warehouses(company_id,id),FOREIGN KEY(company_id,item_id) REFERENCES items(company_id,id));

-- حساب «فروق أرصدة افتتاحية غير معتمدة»: لا يقبل أي سطر إلا من القيد الافتتاحي نفسه، فلا يُقفل في رأس المال ولا يُسوّى يدويًا
CREATE TRIGGER IF NOT EXISTS jl_unapproved_guard BEFORE INSERT ON journal_lines
WHEN (SELECT unapproved FROM accounts WHERE company_id=NEW.company_id AND code=NEW.account_code)=1
 AND NOT EXISTS(SELECT 1 FROM journal_entries e JOIN documents d ON d.company_id=e.company_id AND d.id=e.source_id
                WHERE e.id=NEW.entry_id AND e.source_type='document' AND d.doc_type='opening')
BEGIN SELECT RAISE(ABORT,'حساب فروق أرصدة افتتاحية غير معتمدة: لا يُرحَّل إليه ولا منه حتى اعتماد الرصيد الصحيح'); END;
CREATE TRIGGER IF NOT EXISTS acct_unapproved_frozen BEFORE UPDATE OF unapproved ON accounts WHEN OLD.unapproved=1 AND NEW.unapproved=0
BEGIN SELECT RAISE(ABORT,'اعتماد الرصيد لا يتم بتعديل مباشر'); END;

-- ===== إصلاحات المراجعة =====
-- المخزون السالب ممنوع منعًا تامًا (قرار معتمد: المنع فقط لكل الشركات وكل الأوضاع)
CREATE TRIGGER IF NOT EXISTS bin_no_negative_i BEFORE INSERT ON stock_bin WHEN NEW.qty<0 BEGIN SELECT RAISE(ABORT,'المخزون السالب ممنوع'); END;
CREATE TRIGGER IF NOT EXISTS bin_no_negative_u BEFORE UPDATE ON stock_bin WHEN NEW.qty<0 BEGIN SELECT RAISE(ABORT,'المخزون السالب ممنوع'); END;
-- لا قيمة متبقية لصنف كميته صفر في أي مستودع
CREATE TRIGGER IF NOT EXISTS bin_zero_qty_zero_value_i BEFORE INSERT ON stock_bin WHEN NEW.qty=0 AND NEW.value<>0 BEGIN SELECT RAISE(ABORT,'كمية الصنف صفر ولا يجوز أن تبقى له قيمة'); END;
CREATE TRIGGER IF NOT EXISTS bin_zero_qty_zero_value_u BEFORE UPDATE ON stock_bin WHEN NEW.qty=0 AND NEW.value<>0 BEGIN SELECT RAISE(ABORT,'كمية الصنف صفر ولا يجوز أن تبقى له قيمة'); END;
