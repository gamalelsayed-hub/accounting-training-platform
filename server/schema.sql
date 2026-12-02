PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,name TEXT NOT NULL,pw_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'trainee' CHECK(role IN('trainee','admin')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY,owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,name TEXT NOT NULL,template TEXT NOT NULL,country TEXT NOT NULL,currency TEXT NOT NULL,
 valuation_method TEXT NOT NULL DEFAULT 'wac' CHECK(valuation_method IN('wac','fifo')),
 negative_stock TEXT NOT NULL DEFAULT 'block' CHECK(negative_stock IN('block','warn')),
 exam_mode INTEGER NOT NULL DEFAULT 0 CHECK(exam_mode IN(0,1)),
 default_tax_code TEXT,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ix_company_owner ON companies(owner_user_id);
CREATE TABLE IF NOT EXISTS tax_templates(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,rate TEXT NOT NULL,output_account TEXT,input_account TEXT,active INTEGER NOT NULL DEFAULT 1,PRIMARY KEY(company_id,code));
CREATE TABLE IF NOT EXISTS accounts(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,PRIMARY KEY(company_id,code));
CREATE TABLE IF NOT EXISTS branches(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,UNIQUE(company_id,code));
CREATE TABLE IF NOT EXISTS warehouses(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,branch_id INTEGER NOT NULL REFERENCES branches(id),code TEXT NOT NULL,name TEXT NOT NULL,stock_account TEXT,UNIQUE(company_id,code));
CREATE TABLE IF NOT EXISTS parties(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,kind TEXT NOT NULL CHECK(kind IN('customer','supplier')),code TEXT NOT NULL,name TEXT NOT NULL,city TEXT,opening TEXT NOT NULL DEFAULT '0',UNIQUE(company_id,code));
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,code TEXT NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,price TEXT NOT NULL,UNIQUE(company_id,code));
-- الرصيد الافتتاحي طبقة تكلفة: لا توجد تكلفة نهائية ثابتة للصنف
CREATE TABLE IF NOT EXISTS opening_stock(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),item_id INTEGER NOT NULL REFERENCES items(id),qty TEXT NOT NULL,unit_cost TEXT NOT NULL,PRIMARY KEY(company_id,warehouse_id,item_id));
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY,company_id INTEGER,user_id INTEGER,action TEXT NOT NULL,detail TEXT,ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
