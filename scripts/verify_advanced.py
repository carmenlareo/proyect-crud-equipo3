"""Run the complete test suite only on disposable PostgreSQL/Redis containers."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from time import monotonic, sleep
from uuid import uuid4
import xml.etree.ElementTree as ET

POSTGRES_IMAGE = 'postgres@sha256:f1ea2a1a4fb7b68d4836be1fdcb8a6466a89b072158bf9d97663600538c294c5'
REDIS_IMAGE = 'redis@sha256:7958cfbb9d152f87dadfbc89f1b0b15938f0b81ff8982feb327476f4911935c3'


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--maxfail', type=int, default=0)
    args = parser.parse_args()
    if sys.version_info[:2] != (3,12):
        raise SystemExit('Usar el entorno Python 3.12 acordado por el equipo')
    root = args.repo.resolve()
    if not (root/'app/tests/conftest.py').is_file():
        raise SystemExit('Ejecutar sobre el repositorio del Equipo 3')
    for source in (root/'app').rglob('*.py'):
        compile(source.read_text(encoding='utf-8'),str(source),'exec')
    identifier = uuid4().hex[:12]
    label = 'equipo3-advanced-'+identifier
    containers = []
    output = root/'output/advanced-verification'
    output.mkdir(parents=True, exist_ok=True)
    (output/'junit.xml').unlink(missing_ok=True)
    password, jwt_secret = secrets.token_hex(24), secrets.token_hex(32)

    def docker(*params):
        result = subprocess.run(['docker',*params],capture_output=True,text=True,timeout=60)
        if result.returncode:
            message = result.stderr.replace(password,'[TEST_SECRET]').replace(jwt_secret,'[TEST_SECRET]')
            raise RuntimeError(message.strip())
        return result.stdout.strip()

    def start(kind,image,internal,*params):
        name = f'{label}-{kind}'
        docker('run','--rm','--detach','--name',name,'--label','codex.task='+label,
               '--publish',f'127.0.0.1::{internal}',*params,image,
               *(['postgres','-c','cluster_name='+label,'-c','max_wal_size=64MB'] if kind=='postgres' else
                 ['redis-server','--save','','--appendonly','no']))
        containers.append(name)
        return docker('port',name,f'{internal}/tcp').rsplit(':',1)[1]

    result_code = 1
    metadata = {'run_id':identifier,'postgres_image':POSTGRES_IMAGE,'redis_image':REDIS_IMAGE,
                'services_disposable':True,'development_database_touched':False,'exit_code':1}
    metadata['started_utc'] = datetime.now(timezone.utc).isoformat()
    metadata['python_version'] = sys.version.split()[0]
    metadata['versions'] = {name:importlib.metadata.version(name) for name in
        ('fastapi','SQLAlchemy','psycopg','pytest','redis','websockets')}
    fingerprint=sha256()
    for source in sorted([*(root/'app').rglob('*.py'),*(root/'database').glob('*.sql')]):
        fingerprint.update(source.relative_to(root).as_posix().encode())
        fingerprint.update(source.read_bytes())
    metadata['source_sha256']=fingerprint.hexdigest()
    try:
        docker('image','inspect',POSTGRES_IMAGE,'--format','{{.Id}}')
        docker('image','inspect',REDIS_IMAGE,'--format','{{.Id}}')
        pg_port = start('postgres',POSTGRES_IMAGE,5432,
            '--tmpfs','/var/lib/postgresql:rw,size=512m','--env','POSTGRES_PASSWORD='+password)
        redis_port = start('redis',REDIS_IMAGE,6379,'--tmpfs','/data:rw,size=64m')
        deadline = monotonic()+30
        while True:
            try:
                docker('exec',containers[0],'pg_isready','-U','postgres','-d','postgres')
                if docker('exec',containers[1],'redis-cli','PING') == 'PONG':
                    break
            except RuntimeError:
                if monotonic()>deadline:
                    raise
            sleep(.2)
        import psycopg
        with psycopg.connect(host='127.0.0.1',port=pg_port,dbname='postgres',
                user='postgres',password=password,connect_timeout=3) as connection:
            if connection.execute('SHOW cluster_name').fetchone()[0] != label:
                raise RuntimeError('El servidor no pertenece a esta ejecución')
            metadata['postgres_version'] = connection.execute('SHOW server_version').fetchone()[0]
        env = {key:value for key,value in os.environ.items() if not key.startswith('PG')}
        env.update(DB_HOST='127.0.0.1',DB_PORT=pg_port,DB_NAME='zapateria_test',DB_USER='postgres',
            DB_PASSWORD=password,JWT_SECRET_KEY=jwt_secret,RUN_HTTP_POSTGRES='1',RUN_REDIS_TESTS='1',RUN_FULL_POSTGRES_TESTS='1',
            CACHE_TEST_REDIS_URL=f'redis://127.0.0.1:{redis_port}/0',
            CACHE_REDIS_URL=f'redis://127.0.0.1:{redis_port}/0',CACHE_ENABLED='false',WS_ENABLED='false',
            CACHE_NAMESPACE='equipo3:cache:v1',CACHE_TTL_SECONDS='60',
            CACHE_CONNECT_TIMEOUT='.5',CACHE_SOCKET_TIMEOUT='1',CACHE_MAX_CONNECTIONS='5',
            WS_ALLOWED_ORIGINS='["http://localhost:8000","http://127.0.0.1:8000"]',
            WS_NAMESPACE='equipo3:events:v1',WS_AUTH_TIMEOUT='5',WS_HEARTBEAT_SECONDS='15',
            WS_MAX_CONNECTIONS='100',WS_QUEUE_SIZE='64',JWT_ALGORITHM='HS256',
            ACCESS_TOKEN_EXPIRE_MINUTES='60',ADMIN_EMAIL='',ADMIN_PASSWORD='',
            PYTHONDONTWRITEBYTECODE='1',PGOPTIONS='',PYTHONIOENCODING='utf-8',PYTHONUTF8='1',PYTEST_ADDOPTS='')
        command = [sys.executable,'-m','pytest','-p','no:cacheprovider','-q','--tb=short',
                   '--junitxml='+str(output/'junit.xml'),'app/tests']
        if args.maxfail:
            command.append('--maxfail='+str(args.maxfail))
        print('Servicios temporales preparados; ejecutando suite completa.',flush=True)
        with (output/'pytest.log').open('w',encoding='utf-8') as log:
            process = subprocess.Popen(command,cwd=root,env=env,stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
            try:
                for line in process.stdout:
                    safe = line.replace(password,'[TEST_SECRET]').replace(jwt_secret,'[TEST_SECRET]')
                    log.write(safe)
                    log.flush()
                    print(safe,end='',flush=True)
                result_code = process.wait()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
        if (output/'junit.xml').exists():
            data = (output/'junit.xml').read_text(encoding='utf-8').replace(password,'[TEST_SECRET]').replace(jwt_secret,'[TEST_SECRET]')
            (output/'junit.xml').write_text(data,encoding='utf-8')
            suites = list(ET.fromstring(data).iter('testsuite'))
            metadata['results'] = {key:sum(int(suite.get(key,'0')) for suite in suites)
                                   for key in ('tests','failures','errors','skipped')}
        metadata['exit_code'] = result_code
        redis_info=docker('exec',containers[1],'redis-cli','INFO','server')
        metadata['redis_version']=next(line.split(':',1)[1].strip() for line in redis_info.splitlines()
            if line.startswith('redis_version:'))
    finally:
        for name in reversed(containers):
            if docker('inspect',name,'--format','{{index .Config.Labels "codex.task"}}') != label:
                raise RuntimeError('Identidad del contenedor inesperada; no se elimina')
            docker('stop',name)
        metadata['containers_removed'] = True
        metadata['finished_utc'] = datetime.now(timezone.utc).isoformat()
        (output/'summary.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        print('Contenedores propios eliminados. Resumen sin credenciales:',output/'summary.json',flush=True)
    return result_code


if __name__ == '__main__':
    raise SystemExit(main())
