"""Offline launcher for the Windows x64 distribution."""
from pathlib import Path
import hashlib
import json
import multiprocessing
import os
import socket
import sys
import threading
import time
from urllib.request import build_opener, ProxyHandler

HOME=Path(__file__).resolve().parent
IDENTITY=hashlib.sha256(str(HOME).casefold().encode()).hexdigest()[:20]

def setup(check):
    os.chdir(HOME/'v2')
    for name,folder,fallback,pattern in [
        ('ALGOLOOP_TICKS','TICK_DATA','D:/TICK_DATA','*_tick_data.zip'),
        ('ALGOLOOP_DATA','AlgoLoopData','D:/AlgoLoopData','*/manifest.json')
    ]:
        local=HOME/folder
        local.mkdir(exist_ok=True)
        default=Path(fallback)
        if not check and not any(local.glob(pattern)) and default.is_dir() and any(default.glob(pattern)):
            local=default
        if check:os.environ[name]=str(HOME/'storage'/'self-check'/folder)
        else:os.environ.setdefault(name,str(local))
    os.environ['ALGOLOOP_REPORTS']=str(HOME/'storage'/('self-check/Reports' if check else 'Reports'))
    for key in ('ALGOLOOP_REPORTS','NUMBA_CACHE_DIR'):
        if key in os.environ:Path(os.environ[key]).mkdir(parents=True,exist_ok=True)

def request(url,path):
    opener=build_opener(ProxyHandler({}))
    with opener.open(url+path,timeout=2) as r:
        if r.status!=200:raise RuntimeError(path)
        return r.read()

def browse(url):
    print('Open '+url+' in your browser.')
    try:os.startfile(url)
    except OSError:print('Open the address above manually.')

def listen(check):
    for port in ([0] if check else range(8742,8775)):
        sock=socket.socket()
        try:
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind(('127.0.0.1',port))
            return sock
        except OSError:
            sock.close()
            url='http://127.0.0.1:'+str(port)
            try:
                if json.loads(request(url,'/portable-instance'))==IDENTITY:
                    browse(url)
                    return None
            except (OSError,ValueError,RuntimeError):continue
    raise RuntimeError('No available local port between 8742 and 8774.')

def main():
    check='--check' in sys.argv
    setup(check)
    sock=listen(check)
    if sock is None:return 0
    url='http://127.0.0.1:'+str(sock.getsockname()[1])
    import uvicorn
    from algoloop.api import app
    from algoloop.reports import template
    template()
    # The dashboard is mounted at / and must remain the final route.
    app.add_api_route('/portable-instance',lambda:IDENTITY,include_in_schema=False)
    app.router.routes.insert(0,app.router.routes.pop())
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=sock.getsockname()[1],access_log=False,log_level='warning'))
    errors=[]
    def ready():
        try:
            for _ in range(600):
                if server.started:break
                time.sleep(.1)
            if not server.started:raise RuntimeError('The local server failed to start.')
            if json.loads(request(url,'/portable-instance'))!=IDENTITY:raise RuntimeError('Wrong app instance')
            if not check:
                print('Tick folder:',os.environ['ALGOLOOP_TICKS'])
                print('Minute datasets:',os.environ['ALGOLOOP_DATA'])
                print('Keep this window open. Press Ctrl+C to stop AlgoLoop.')
                browse(url)
                return
            import re
            index=request(url,'/').decode()
            assets=re.findall(r'["\'](/assets/[^"\']+)["\']',index)
            if len(assets)<2 or not all(request(url,path) for path in assets):raise RuntimeError('Dashboard assets unavailable')
            for path in ('/datasets','/reports','/strategy-tags','/openapi.json'):json.loads(request(url,path))
            request(url,'/verification')
            from concurrent.futures import ProcessPoolExecutor
            from algoloop.ticks import one_day
            with ProcessPoolExecutor(max_workers=1) as pool:
                result=pool.submit(one_day,('2001-01-01',[])).result(timeout=90)
                if result[1]:raise RuntimeError('Expected an empty isolated session')
            import duckdb,pyarrow,scipy,pandas,zstandard
            from numba import njit
            if njit(lambda x:x+1)(1)!=2:raise RuntimeError('Compiled engine failure')
            if duckdb.sql('select 1').fetchall()!=[(1,)]:raise RuntimeError('DuckDB failure')
            print('Self-check passed. API, dashboard, reports, worker process and compiled engine are ready.')
        except Exception as exc:
            import traceback
            traceback.print_exc()
            errors.append(str(exc))
        finally:
            if check or errors:server.should_exit=True
    thread=threading.Thread(target=ready,daemon=True)
    thread.start()
    try:server.run(sockets=[sock])
    finally:sock.close()
    if server.started:thread.join(timeout=5)
    return int(bool(errors) or not server.started or thread.is_alive())

if __name__=='__main__':
    multiprocessing.freeze_support()
    raise SystemExit(main())
