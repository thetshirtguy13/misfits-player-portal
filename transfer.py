"""One-time Render transfer. No public routes, no source writes, no credentials in output."""
import os,sys,subprocess,hashlib,tempfile,traceback
from urllib.parse import urlsplit,unquote
import psycopg,boto3
from psycopg import sql
from pathlib import Path

active="""app_setting audit_log baseball_scenario chat_message chat_poll_option chat_poll_vote chat_read_state consent_request finance_account finance_entry finance_setting game_stat media organization payment_notice portal_notification push_subscription roster_family_link roster_player_link roster_profile schedule_event team team_membership user workout workout_completion""".split()
def note(*args): print("BASEBALL",*args,flush=True)
def env(url):
    p=urlsplit(url)
    return dict(PATH=os.environ["PATH"],PGHOST=p.hostname,PGPORT=str(p.port or 5432),
        PGDATABASE=unquote(p.path[1:]),PGUSER=unquote(p.username),PGPASSWORD=unquote(p.password),
        PGCONNECT_TIMEOUT='10',PGSSLMODE='require' if 'supabase' in p.hostname else 'prefer')
def run(args,e=None,data=None):
    r=subprocess.run(args,input=data,capture_output=True,env=e,timeout=100)
    if r.returncode:
        for reason in ['permission denied','does not exist','already exists','version mismatch','invalid snapshot','violates','unrecognized','not supported','syntax error','timeout','authentication failed']:
            if reason in r.stderr.decode(errors='ignore'):note(args[0],reason)
        raise RuntimeError(args[0])
    return r.stdout
def digest(b):return hashlib.sha256(b).digest()
def scan(db,t):
    return db.execute(sql.SQL("select count(*),md5(coalesce(string_agg(h,'' order by h),'')) from (select md5(to_jsonb(x)::text) h from public.{} x) s").format(sql.Identifier(t))).fetchone()
def files(src,dst):
    keys=src.execute("select distinct object_key from public.media").fetchall()
    client=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT_URL'],aws_access_key_id=os.environ['S3_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['S3_SECRET_ACCESS_KEY'],region_name=os.getenv('S3_REGION','us-east-1'))
    for key, in keys:
        f=client.get_object(Bucket=os.environ['S3_BUCKET'],Key=key)
        body=f['Body'].read()
        assert len(body)==f['ContentLength'] and len(body)>0
        dst.execute('insert into baseball_store.files values(%s,%s) on conflict (object_key) do nothing',(key,body))
        assert digest(dst.execute('select payload from baseball_store.files where object_key=%s',(key,)).fetchone()[0])==digest(body)
    note('verified files',len(keys))
def migrate(final):
    source=os.environ['DATABASE_URL']
    target=os.environ['BASEBALL_TARGET_URL']
    assert urlsplit(target).hostname.split('.')[0]=='dpg-dcqim8rrjlhs738fu5c0-a'
    assert 'supabase' in urlsplit(source).hostname
    with psycopg.connect(source,connect_timeout=12) as src, psycopg.connect(target,connect_timeout=12) as dst:
        src.execute('set transaction isolation level repeatable read, read only')
        src.execute("set time zone 'UTC'")
        dst.execute("set time zone 'UTC'")
        if dst.execute("select to_regclass('baseball_store.verified')").fetchone()[0]:
            note('already migrated')
            return
        assert not dst.execute("select count(*) from pg_tables where schemaname='public'").fetchone()[0]
        dst.execute('create schema if not exists baseball_store')
        dst.execute('create table if not exists baseball_store.files(object_key text primary key, payload bytea not null)')
        dst.execute('create table if not exists baseball_store.snapshots(created_at timestamptz default now(), archive bytea not null)')
        dst.execute('create table if not exists baseball_store.chunks(object_key text,part integer,payload bytea not null,primary key(object_key,part))')
        snapshot=src.execute("select pg_export_snapshot()").fetchone()[0]
        tables=[r[0] for r in src.execute("select tablename from pg_tables where schemaname='public'")]
        assert len(tables)>=47 and set(active)<=set(tables)
        note('source tables',len(tables))
        flags=['pg_dump','-Fc','--no-owner','--no-acl','--snapshot='+snapshot]
        backup=run(flags+['-t','public.*','-t','auth.users','-t','auth.identities','-t','storage.objects','-t','storage.buckets'],env(source))
        full=run(flags+['-n','public'],env(source))
        run(['pg_restore','-f','-'],data=full)
        dst.execute('insert into baseball_store.snapshots(archive) values(%s)',(full,))
        run(['pg_restore','-f','-'],data=backup)
        saved=dst.execute('insert into baseball_store.snapshots(archive) values(%s) returning archive',(backup,)).fetchone()[0]
        assert digest(saved)==digest(backup)
        note('backup verified')
        files(src,dst)
        if final:
            dst.execute('create schema baseball_legacy')
            for t in sorted(set(tables)-set(active)):
                rows=src.execute(sql.SQL("select to_jsonb(x)::text from public.{} x").format(sql.Identifier(t))).fetchall()
                dst.execute(sql.SQL("create table baseball_legacy.{} (original_record jsonb not null)").format(sql.Identifier(t)))
                with dst.cursor() as c:
                    c.executemany(sql.SQL("insert into baseball_legacy.{} values(%s::jsonb)").format(sql.Identifier(t)),rows)
                copied=dst.execute(sql.SQL('select original_record::text from baseball_legacy.{}').format(sql.Identifier(t))).fetchall()
                assert sorted(rows)==sorted(copied)
            note('legacy tables verified',len(tables)-len(active))
        data=run(flags+['-tpublic."'+t+'"' for t in active],env(source))
        ddl=run(['pg_restore','--no-owner','--no-acl','-f','-'],data=data)
        note('testing portal restore')
        run(['psql','-X','-q','-v','ON_ERROR_STOP=1'],env(target),b'BEGIN;\n'+ddl+b'\n'+(b'COMMIT;' if final else b'ROLLBACK;'))
        if not final:
            note('trial complete')
            return
        for t in active:
            a=scan(src,t)
            assert a==scan(dst,t),t
            if t in ('user','team','schedule_event'):note(t,a[0])
        seq="select sequencename,last_value from pg_sequences where schemaname='public'"
        restored=dict(dst.execute(seq).fetchall())
        original=dict(src.execute(seq).fetchall())
        assert restored and restored.items()<=original.items()
        assert set(restored)=={name for name in original if name in {t+'_id_seq' for t in active}}
        note('sequences',len(restored))
        note('verified all portal tables and sequences')
        dst.execute('create table baseball_store.verified as select now() as completed')
    note('transfer committed')
if __name__=='__main__':
    try:migrate(sys.argv[1]=='copy')
    except Exception as e:
        note('stopped',type(e).__name__,[(x.name,x.lineno) for x in traceback.extract_tb(e.__traceback__) if x.filename.endswith('transfer.py')])
        sys.exit(1)
