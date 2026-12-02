# -*- coding: utf-8 -*-
"""اختبار فعلي على PostgreSQL 16 لمخطط db/schema.sql (النموذج الأولي) وسياسات RLS فيه.
تنبيه: الخلفية الحالية تعمل على SQLite بمخطط server/schema.sql؛ هذا الاختبار لا يثبت أن الخلفية تعمل على PostgreSQL،
بل يقيس ما في مخطط PostgreSQL الموجود فعلًا: هل يحمَّل، وهل يعزل RLS الشركات، وما الجداول غير المحمية.
التشغيل: PGHOST=/tmp PGPORT=55432 python3 -m server.tests.pg_rls_prototype   (يحتاج خادم PostgreSQL ومستخدم postgres)"""
import json, os, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "docs", "pg_rls_prototype.json")
DB = "atp_rls_test"


def psql(sql, db=DB, user="postgres", ok_fail=False):
    p = subprocess.run(["psql", "-U", user, "-d", db, "-At", "-v", "ON_ERROR_STOP=1", "-q", "-c", sql], capture_output=True, text=True)
    if p.returncode and not ok_fail:
        raise RuntimeError(p.stderr)
    return p.returncode, (p.stdout.strip() if not p.returncode else p.stderr.strip())


def as_app(uid, sql):
    pre = f"SET app.user_id = '{uid}'; " if uid is not None else ""
    return psql(pre + sql, user="app_user", ok_fail=True)


def main():
    R = {"schema_file": "db/schema.sql", "note": "النموذج الأولي لـ PostgreSQL؛ الخلفية الفعلية على SQLite ولم تُنقل بعد"}
    psql(f"DROP DATABASE IF EXISTS {DB}", db="postgres"); psql(f"CREATE DATABASE {DB}", db="postgres")
    rc = subprocess.run(["psql", "-U", "postgres", "-d", DB, "-v", "ON_ERROR_STOP=1", "-q", "-f", os.path.join(ROOT, "db", "schema.sql")], capture_output=True, text=True)
    R["schema_loads"] = rc.returncode == 0
    rc = subprocess.run(["psql", "-U", "postgres", "-d", DB, "-v", "ON_ERROR_STOP=1", "-q", "-f", os.path.join(ROOT, "db", "load_cases.sql")], capture_output=True, text=True)
    R["cases_load"] = rc.returncode == 0
    R["tables"] = int(psql("select count(*) from information_schema.tables where table_schema='public'")[1])
    R["rls_tables"] = psql("select string_agg(relname,',' order by relname) from pg_class where relrowsecurity")[1].split(",")
    R["company_tables_without_rls"] = psql("""select string_agg(distinct c.table_name,',' order by c.table_name) from information_schema.columns c join pg_class p on p.relname=c.table_name
        where c.table_schema='public' and c.column_name='company_id' and not p.relrowsecurity""")[1].split(",")
    # بيانات شركتين لمستخدمين مختلفين (بصلاحية المالك)
    psql("""DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='app_user') THEN CREATE ROLE app_user LOGIN; END IF; END $$;
      GRANT USAGE ON SCHEMA public TO app_user; GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO app_user; GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_user;
      INSERT INTO users(id,name,email,role) VALUES (9001,'A','a@t','trainee'),(9002,'B','b@t','trainee');
      INSERT INTO companies(id,owner_user_id,template_id,name) VALUES (8001,9001,(SELECT id FROM sector_templates LIMIT 1),'A co'),(8002,9002,(SELECT id FROM sector_templates LIMIT 1),'B co');
      INSERT INTO accounts(company_id,code,name,type) VALUES (8001,'1100','cash','asset'),(8001,'4100','sales','revenue'),(8002,'1100','cash','asset'),(8002,'4100','sales','revenue');
      INSERT INTO journal_entries(id,company_id,entry_date,source) VALUES (7001,8001,'2026-01-02','manual'),(7002,8002,'2026-01-02','manual');
      INSERT INTO journal_lines(entry_id,line_no,company_id,account_code,debit,credit) VALUES (7001,1,8001,'1100',100,0),(7001,2,8001,'4100',0,100),(7002,1,8002,'1100',555,0),(7002,2,8002,'4100',0,555);""")
    t = {}
    t["A_sees_only_own_company"] = as_app(9001, "select string_agg(id::text,',') from companies")[1] == "8001"
    t["A_sees_only_own_accounts"] = as_app(9001, "select count(*) from accounts where company_id=8002")[1] == "0"
    t["A_sees_only_own_lines"] = as_app(9001, "select coalesce(sum(debit),0)::int from journal_lines")[1] == "100"
    t["A_cannot_read_B_entry_by_id"] = as_app(9001, "select count(*) from journal_entries where id=7002")[1] == "0"
    rc, out = as_app(9001, "insert into accounts(company_id,code,name,type) values (8002,'9999','x','asset')")
    t["A_cannot_insert_into_B"] = rc != 0 and "row-level security" in out
    rc, out = as_app(9001, "update journal_lines set debit=1 where company_id=8002 returning 1")
    t["A_update_on_B_affects_nothing"] = rc == 0 and out == ""
    rc, out = as_app(9001, "delete from accounts where company_id=8002 returning 1")
    t["A_delete_on_B_affects_nothing"] = rc == 0 and out == ""
    rc, out = as_app(9001, "update companies set owner_user_id=9001 where id=8002 returning 1")
    t["A_cannot_take_over_B_company"] = rc == 0 and out == ""
    rc, out = as_app(None, "select count(*) from companies")
    t["no_user_setting_fails_closed"] = rc != 0 or out == "0"
    R["no_user_setting_result"] = out[:160]
    # فجوات: جداول بلا RLS تُقرأ عبر الشركات
    psql("INSERT INTO items(company_id,code,name,unit) VALUES (8002,'X1','B item','u')" if "items" in R["company_tables_without_rls"] else "select 1", ok_fail=True)
    rc, out = as_app(9001, "select count(*) from items where company_id=8002")
    R["gap_items_of_B_visible_to_A"] = out
    rc, out = as_app(9001, "select count(*) from parties where company_id=8002")
    R["gap_parties_of_B_visible_to_A_count"] = out
    # سطر قيد لشركة A تحت قيد شركة B: هل يمنعه المخطط؟
    rc, out = psql("BEGIN; INSERT INTO journal_lines(entry_id,line_no,company_id,account_code,debit,credit) VALUES (7002,3,8001,'1100',1,0),(7002,4,8001,'4100',0,1); ROLLBACK;", ok_fail=True)
    R["gap_line_company_differs_from_entry_company_allowed"] = rc == 0
    owner = psql("select relforcerowsecurity from pg_class where relname='journal_lines'")[1]
    R["force_rls_for_table_owner"] = owner == "t"
    R["tests"] = t
    R["summary"] = {"rls_isolation_tests_passed": sum(t.values()), "rls_isolation_tests_total": len(t),
                    "gaps": [g for g, v in (("جداول تحمل company_id بلا RLS: " + ",".join(R["company_tables_without_rls"]), bool(R["company_tables_without_rls"])),
                                            ("سطر قيد يمكن أن يحمل شركة غير شركة قيده (لا مفتاح مركّب)", R["gap_line_company_differs_from_entry_company_allowed"]),
                                            ("مالك الجداول يتجاوز RLS (لا FORCE ROW LEVEL SECURITY)؛ يجب ألا يتصل التطبيق به", not R["force_rls_for_table_owner"])) if v]}
    psql(f"DROP DATABASE IF EXISTS {DB}", db="postgres")
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(R, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: R[k] for k in ("schema_loads", "cases_load", "tables", "rls_tables", "tests", "summary", "gap_items_of_B_visible_to_A")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
