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
 source_type TEXT,source_id INTEGER,reverses_id INTEGER,reversed_by_id INTEGER,created_by INTEGER REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,case_code TEXT,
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
 status TEXT NOT NULL DEFAULT 'submitted' CHECK(status IN('submitted','cancelled')),memo TEXT,data TEXT,journal_entry_id INTEGER,cancelled_on TEXT,case_code TEXT,created_by INTEGER REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
-- ===== المرحلة 4أ: دورة الشراء (أمر شراء ← استلام ← فاتورة ← دفع) =====
-- سطور المستند: الكميات ×1000 والقيم بالوحدة الصغرى؛ src_line_id يربط السطر بسطر المستند السابق في السلسلة
CREATE TABLE IF NOT EXISTS doc_lines(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,doc_id INTEGER NOT NULL,line_no INTEGER NOT NULL,item_id INTEGER NOT NULL,warehouse_id INTEGER,
 qty INTEGER NOT NULL CHECK(qty>0),unit_minor INTEGER NOT NULL CHECK(unit_minor>=0),value_minor INTEGER NOT NULL CHECK(value_minor>=0),net_minor INTEGER NOT NULL DEFAULT 0 CHECK(net_minor>=0),src_line_id INTEGER,
 UNIQUE(company_id,id),UNIQUE(doc_id,line_no),
 FOREIGN KEY(company_id,doc_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,item_id) REFERENCES items(company_id,id),
 FOREIGN KEY(company_id,warehouse_id) REFERENCES warehouses(company_id,id),
 FOREIGN KEY(company_id,src_line_id) REFERENCES doc_lines(company_id,id));
CREATE INDEX IF NOT EXISTS ix_dl_src ON doc_lines(company_id,src_line_id);
CREATE TABLE IF NOT EXISTS doc_amounts(
 company_id INTEGER NOT NULL,doc_id INTEGER NOT NULL,party_id INTEGER NOT NULL,net INTEGER NOT NULL CHECK(net>=0),tax INTEGER NOT NULL CHECK(tax>=0),gross INTEGER NOT NULL CHECK(gross>0),
 PRIMARY KEY(company_id,doc_id),
 FOREIGN KEY(company_id,doc_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,party_id) REFERENCES parties(company_id,id));
CREATE TABLE IF NOT EXISTS payment_allocations(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,payment_doc_id INTEGER NOT NULL,invoice_doc_id INTEGER NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),
 UNIQUE(payment_doc_id,invoice_doc_id),
 FOREIGN KEY(company_id,payment_doc_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,invoice_doc_id) REFERENCES documents(company_id,id));
-- حساب الذمم الخاص بطرف معيّن (مثل مورد خارجي 2110)؛ الأصل هو دور payable
CREATE TABLE IF NOT EXISTS party_accounts(company_id INTEGER NOT NULL,party_id INTEGER NOT NULL,role TEXT NOT NULL CHECK(role IN('payable','receivable')),account_code TEXT NOT NULL,
 PRIMARY KEY(company_id,party_id,role),FOREIGN KEY(company_id,party_id) REFERENCES parties(company_id,id),FOREIGN KEY(company_id,account_code) REFERENCES accounts(company_id,code));

CREATE TRIGGER IF NOT EXISTS dl_no_update BEFORE UPDATE ON doc_lines BEGIN SELECT RAISE(ABORT,'سطور المستند غير قابلة للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS dl_no_delete BEFORE DELETE ON doc_lines BEGIN SELECT RAISE(ABORT,'سطور المستند غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
CREATE TRIGGER IF NOT EXISTS da_no_update BEFORE UPDATE ON doc_amounts BEGIN SELECT RAISE(ABORT,'مبالغ المستند غير قابلة للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS da_no_delete BEFORE DELETE ON doc_amounts BEGIN SELECT RAISE(ABORT,'مبالغ المستند غير قابلة للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
CREATE TRIGGER IF NOT EXISTS pa_no_update BEFORE UPDATE ON payment_allocations BEGIN SELECT RAISE(ABORT,'التخصيص غير قابل للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS pa_no_delete BEFORE DELETE ON payment_allocations BEGIN SELECT RAISE(ABORT,'التخصيص غير قابل للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
-- الكمية المحوّلة من سطر سابق لا تتجاوز كميته، ونفس الصنف، ونوع المصدر صحيح (النشطة فقط: المستند غير الملغى)
CREATE TRIGGER IF NOT EXISTS dl_chain_check BEFORE INSERT ON doc_lines WHEN NEW.src_line_id IS NOT NULL
BEGIN
 SELECT RAISE(ABORT,'سطر المصدر غير موجود') WHERE NOT EXISTS(SELECT 1 FROM doc_lines WHERE company_id=NEW.company_id AND id=NEW.src_line_id);
 SELECT RAISE(ABORT,'الصنف لا يطابق سطر المصدر') WHERE (SELECT item_id FROM doc_lines WHERE company_id=NEW.company_id AND id=NEW.src_line_id)<>NEW.item_id;
 SELECT RAISE(ABORT,'مستند المصدر ملغى') WHERE (SELECT d.status FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id WHERE l.company_id=NEW.company_id AND l.id=NEW.src_line_id)<>'submitted';
 SELECT RAISE(ABORT,'الكمية تتجاوز المتبقي من سطر المصدر') WHERE NEW.qty + COALESCE((SELECT SUM(l.qty) FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id WHERE l.company_id=NEW.company_id AND l.src_line_id=NEW.src_line_id AND d.status='submitted'),0) > (SELECT qty FROM doc_lines WHERE company_id=NEW.company_id AND id=NEW.src_line_id);
END;
-- التخصيص: دفعة موردين على فاتورة شراء لنفس الطرف، دون تجاوز رصيد الفاتورة المتبقي أو مبلغ الدفعة
CREATE TRIGGER IF NOT EXISTS pa_check BEFORE INSERT ON payment_allocations
BEGIN
 SELECT RAISE(ABORT,'التخصيص يربط دفعة/مرتجع شراء بفاتورة شراء، أو سند قبض/مرتجع بيع بفاتورة بيع، فقط') WHERE NOT (
   ((SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.payment_doc_id)='payment-out' AND (SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.invoice_doc_id)='purchase-invoice')
   OR ((SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.payment_doc_id)='payment-in' AND (SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.invoice_doc_id)='sales-invoice')
   OR ((SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.payment_doc_id)='sales-return' AND (SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.invoice_doc_id)='sales-invoice')
   OR ((SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.payment_doc_id)='purchase-return' AND (SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.invoice_doc_id)='purchase-invoice'));
 SELECT RAISE(ABORT,'الفاتورة ملغاة') WHERE (SELECT status FROM documents WHERE company_id=NEW.company_id AND id=NEW.invoice_doc_id)<>'submitted';
 SELECT RAISE(ABORT,'طرف الدفعة/السند لا يطابق طرف الفاتورة') WHERE (SELECT party_id FROM doc_amounts WHERE company_id=NEW.company_id AND doc_id=NEW.payment_doc_id) IS NOT (SELECT party_id FROM doc_amounts WHERE company_id=NEW.company_id AND doc_id=NEW.invoice_doc_id);
 SELECT RAISE(ABORT,'التخصيص يتجاوز الرصيد المتبقي للفاتورة') WHERE NEW.amount + COALESCE((SELECT SUM(a.amount) FROM payment_allocations a JOIN documents d ON d.company_id=a.company_id AND d.id=a.payment_doc_id WHERE a.company_id=NEW.company_id AND a.invoice_doc_id=NEW.invoice_doc_id AND d.status='submitted'),0) > (SELECT gross FROM doc_amounts WHERE company_id=NEW.company_id AND doc_id=NEW.invoice_doc_id);
 SELECT RAISE(ABORT,'التخصيص يتجاوز مبلغ الدفعة') WHERE NEW.amount + COALESCE((SELECT SUM(amount) FROM payment_allocations WHERE company_id=NEW.company_id AND payment_doc_id=NEW.payment_doc_id),0) > (SELECT gross FROM doc_amounts WHERE company_id=NEW.company_id AND doc_id=NEW.payment_doc_id);
END;
-- لا يُلغى مستند له مستندات لاحقة نشطة (تحويلات أو تخصيصات دفع)
CREATE TRIGGER IF NOT EXISTS doc_cancel_guard BEFORE UPDATE OF status ON documents WHEN NEW.status='cancelled' AND OLD.status='submitted'
BEGIN
 SELECT RAISE(ABORT,'توجد مستندات لاحقة نشطة مرتبطة بهذا المستند؛ ألغِها أولًا') WHERE EXISTS(
   SELECT 1 FROM doc_lines l JOIN doc_lines n ON n.company_id=l.company_id AND n.src_line_id=l.id JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id
   WHERE l.company_id=OLD.company_id AND l.doc_id=OLD.id AND nd.status='submitted');
 SELECT RAISE(ABORT,'توجد دفعات مخصصة لهذه الفاتورة؛ ألغِها أولًا') WHERE EXISTS(
   SELECT 1 FROM payment_allocations a JOIN documents p ON p.company_id=a.company_id AND p.id=a.payment_doc_id WHERE a.company_id=OLD.company_id AND a.invoice_doc_id=OLD.id AND p.status='submitted');
END;

-- ===== المرحلة 4ج: تحصيل الأرصدة الافتتاحية للعملاء =====
CREATE TABLE IF NOT EXISTS opening_allocations(
 id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,payment_doc_id INTEGER NOT NULL,party_id INTEGER NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),
 UNIQUE(payment_doc_id,party_id),
 FOREIGN KEY(company_id,payment_doc_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,party_id) REFERENCES parties(company_id,id));
CREATE TRIGGER IF NOT EXISTS oa_no_update BEFORE UPDATE ON opening_allocations BEGIN SELECT RAISE(ABORT,'التخصيص غير قابل للتعديل'); END;
CREATE TRIGGER IF NOT EXISTS oa_no_delete BEFORE DELETE ON opening_allocations BEGIN SELECT RAISE(ABORT,'التخصيص غير قابل للحذف') WHERE NOT EXISTS(SELECT 1 FROM reset_guard WHERE company_id=OLD.company_id); END;
CREATE TRIGGER IF NOT EXISTS oa_check BEFORE INSERT ON opening_allocations
BEGIN
 SELECT RAISE(ABORT,'تحصيل الرصيد الافتتاحي يكون بسند قبض فقط') WHERE (SELECT doc_type FROM documents WHERE company_id=NEW.company_id AND id=NEW.payment_doc_id)<>'payment-in';
 SELECT RAISE(ABORT,'الطرف ليس عميلًا أو لا يطابق سند القبض') WHERE (SELECT party_id FROM doc_amounts WHERE company_id=NEW.company_id AND doc_id=NEW.payment_doc_id) IS NOT NEW.party_id
   OR (SELECT kind FROM parties WHERE company_id=NEW.company_id AND id=NEW.party_id)<>'customer';
 SELECT RAISE(ABORT,'التحصيل يتجاوز الرصيد الافتتاحي المتبقي للعميل') WHERE NEW.amount + COALESCE((SELECT SUM(a.amount) FROM opening_allocations a JOIN documents d ON d.company_id=a.company_id AND d.id=a.payment_doc_id WHERE a.company_id=NEW.company_id AND a.party_id=NEW.party_id AND d.status='submitted'),0)
   > (SELECT CAST(ROUND(CAST(opening AS REAL)*100) AS INTEGER) FROM parties WHERE company_id=NEW.company_id AND id=NEW.party_id);
END;
-- ===== المرحلة 8: قواعد تصنيف التدفق النقدي (قابلة للتعديل لكل شركة؛ الافتراضي في statements.py) =====
CREATE TABLE IF NOT EXISTS cashflow_rules(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,prefix TEXT NOT NULL,category TEXT NOT NULL CHECK(category IN('operating','investing','financing')),PRIMARY KEY(company_id,prefix));

-- ===== حالات تدريب يضيفها مالك المنصة (عامة لكل المتدربين، ليست تابعة لشركة) =====
CREATE TABLE IF NOT EXISTS custom_cases(id INTEGER PRIMARY KEY,activity TEXT NOT NULL,code TEXT NOT NULL,level TEXT NOT NULL CHECK(level IN('beginner','intermediate','advanced')),situation TEXT NOT NULL,screen TEXT NOT NULL DEFAULT '',explanation TEXT NOT NULL DEFAULT '',entries TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)),created_by INTEGER,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(activity,code));
CREATE TABLE IF NOT EXISTS custom_days(id INTEGER PRIMARY KEY,code TEXT NOT NULL UNIQUE,title TEXT NOT NULL,date TEXT NOT NULL,story TEXT NOT NULL,att TEXT NOT NULL DEFAULT '[]',tasks TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 0 CHECK(active IN(0,1)),created_by INTEGER,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);

-- ===== تعديلات المالك على الحالات الثابتة (مسودة ثم نشر) واعتماد الحالات المفترضة؛ الأصل في الملفات لا يُمسّ =====
CREATE TABLE IF NOT EXISTS case_overrides(id INTEGER PRIMARY KEY,activity TEXT NOT NULL,code TEXT NOT NULL,level TEXT NOT NULL CHECK(level IN('beginner','intermediate','advanced')),situation TEXT NOT NULL,screen TEXT NOT NULL DEFAULT '',explanation TEXT NOT NULL DEFAULT '',entries TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 0 CHECK(active IN(0,1)),updated_by INTEGER,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(activity,code));
CREATE TABLE IF NOT EXISTS case_approvals(code TEXT PRIMARY KEY,approved INTEGER NOT NULL CHECK(approved IN(0,1)),updated_by INTEGER,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
-- نشاط اليوم المخصص (غائب = trade): جدول مستقل لأن CREATE IF NOT EXISTS لا يضيف عمودًا لقاعدة قائمة
CREATE TABLE IF NOT EXISTS custom_day_meta(code TEXT PRIMARY KEY,activity TEXT NOT NULL);
-- هل تدخل الحالة المخصصة في الاختبار والشهادة؟ (غائب = لا). جدول مستقل لأن CREATE IF NOT EXISTS لا يضيف عمودًا لقاعدة قائمة
CREATE TABLE IF NOT EXISTS lms_nodes(id INTEGER PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN('section','course','topic','lesson')),parent_id INTEGER,title TEXT NOT NULL,sort INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 0 CHECK(active IN(0,1)),data TEXT NOT NULL DEFAULT '{}',created_by INTEGER,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
-- الدورات: قسم ← دورة ← موضوع ← درس (عقدة واحدة والتفاصيل JSON)؛ المسودة لا يراها غير المالك
CREATE TABLE IF NOT EXISTS custom_case_meta(activity TEXT NOT NULL,code TEXT NOT NULL,in_exam INTEGER NOT NULL DEFAULT 0 CHECK(in_exam IN(0,1)),PRIMARY KEY(activity,code));
CREATE TABLE IF NOT EXISTS trainee_progress(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,data TEXT NOT NULL DEFAULT '{}',updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS quiz_attempts(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,node_id INTEGER NOT NULL,qs TEXT NOT NULL,answers TEXT NOT NULL DEFAULT '{}',started REAL NOT NULL,finished INTEGER NOT NULL DEFAULT 0 CHECK(finished IN(0,1)),score INTEGER NOT NULL DEFAULT 0,passed INTEGER NOT NULL DEFAULT 0 CHECK(passed IN(0,1)),ended TEXT);
CREATE TABLE IF NOT EXISTS certificates(code TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,node_id INTEGER NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,holder TEXT NOT NULL,score INTEGER NOT NULL,issued TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(user_id,node_id));
CREATE TABLE IF NOT EXISTS user_plans(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN('free','pro')),until TEXT,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS orgs(id INTEGER PRIMARY KEY,name TEXT NOT NULL,domain TEXT,seats INTEGER NOT NULL DEFAULT 0,until TEXT,auto_join INTEGER NOT NULL DEFAULT 0 CHECK(auto_join IN(0,1)),scope TEXT NOT NULL DEFAULT '[]',active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS org_members(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,email TEXT NOT NULL,user_id INTEGER,role TEXT NOT NULL DEFAULT 'member' CHECK(role IN('admin','member')),added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,removed INTEGER NOT NULL DEFAULT 0,UNIQUE(org_id,email));
CREATE TABLE IF NOT EXISTS email_tokens(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,kind TEXT NOT NULL CHECK(kind IN('verify','reset')),expires REAL NOT NULL,used INTEGER NOT NULL DEFAULT 0 CHECK(used IN(0,1)),created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS email_verified(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
-- ===== ربط استوديو المحاضرات: مفاتيح مُجزّأة يُنشئها المدير، وسجل منع التكرار لإضافة الدروس =====
CREATE TABLE IF NOT EXISTS studio_keys(id INTEGER PRIMARY KEY,token_hash TEXT NOT NULL UNIQUE,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,name TEXT NOT NULL,hint TEXT NOT NULL DEFAULT '',created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,last_used TEXT,revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN(0,1)));
CREATE TABLE IF NOT EXISTS studio_idem(idem TEXT PRIMARY KEY,node_id INTEGER NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
