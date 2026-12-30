"""Read-only checks for the migrated portal. Does not connect to Supabase."""
import os
import psycopg

def verify():
    with psycopg.connect(os.environ['BASEBALL_TARGET_URL'],connect_timeout=10) as db:
        db.execute('set transaction read only')
        assert db.execute("select completed from baseball_store.verified").fetchone()
        for schema in ('public','baseball_legacy'):
            n=db.execute('select count(*) from pg_tables where schemaname=%s',(schema,)).fetchone()[0]
            print(schema, n, 'tables')
        print('Database bytes:', db.execute('select pg_database_size(current_database())').fetchone()[0])
        assert not db.execute("""select count(*) from public.media m
          where not exists (select from baseball_store.files f where f.object_key=m.object_key)
            and not exists (select from baseball_store.chunks c where c.object_key=m.object_key)""").fetchone()[0]
        print('All media present')

if __name__=='__main__':
    verify()
