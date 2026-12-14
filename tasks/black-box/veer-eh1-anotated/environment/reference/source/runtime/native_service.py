#!/usr/bin/env python3
"""Private single-instance row reference service. Public responses expose pins only."""
from logging.handlers import RotatingFileHandler
from pathlib import Path
import argparse
import json
import logging
import os
import select
import signal
import socket
import socketserver
import threading

from native_model import (Installation, Models, Invalid, Busy, Cancelled,
                          CONTROL_BYTES, BUFFER_BYTES)


def send(conn, obj):
    data = json.dumps(obj,separators=(',',':'),allow_nan=False).encode('ascii')+b'\n'
    if len(data)>CONTROL_BYTES:
        raise RuntimeError('private response exceeded control boundary')
    conn.sendall(data)


class Service:
    def __init__(self, install):
        self.install = install
        self.models = Models(install)
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        self.connections = set()

    def info(self):
        return {'format':'chip-row-probe-info-v2','top':'dut',
            'ports':self.install.interface['ports'],
            'submission':self.install.interface.get('submission'),'srams':self.install.interface.get('srams'),
            'input_bits':self.install.input_width,'output_bits':self.install.output_width,
            'stimulus_format':'packed-binary4-lf-v1','output_format':'packed-binary4-lf-v1',
            'alphabet':'01xz','timing':{'time_unit':'ns','time_precision':'ps',
                'initial_input_value':'0','initial_settle_ns':1,'row_hold_ns':25,
                'drive_time_ns':'1+25*k','sample_time_ns':'26+25*k'},
            'state':{'sessions':True,'run':'new chip instance',
                'append':'same chip, next row, no reset or time restart',
                'read':'current outputs without advancing time'},
            'limits':{'max_control_bytes':CONTROL_BYTES,'max_live_instances':1,
                'max_rows':None,'max_input_bytes':None,'max_output_bytes':None,
                'max_calls':None,'operation_timeout_sec':None,'io_timeout_sec':None,
                'upload_timeout_sec':None,'idle_timeout_sec':None,'lifetime_sec':None},
            'current':self.models.entries()}

    def header(self, conn):
        pending = bytearray()
        while b'\n' not in pending:
            if self.stopping.is_set():
                raise Cancelled('service stopping')
            ready,_,_=select.select([conn],[],[],0.1)
            if not ready:
                continue
            data=conn.recv(min(BUFFER_BYTES,CONTROL_BYTES+1-len(pending)))
            if not data:
                raise Cancelled('request disconnected')
            pending.extend(data)
            if len(pending)>CONTROL_BYTES and b'\n' not in pending[:CONTROL_BYTES]:
                raise Invalid('control request exceeds 16777216 bytes including LF')
        line,rest=bytes(pending).split(b'\n',1)
        if len(line)+1>CONTROL_BYTES:
            raise Invalid('control request exceeds 16777216 bytes including LF')
        try:
            def pairs(items):
                obj={}
                for key,value in items:
                    if key in obj:
                        raise ValueError('duplicate field')
                    obj[key]=value
                return obj
            request=json.loads(line,object_pairs_hook=pairs,
                    parse_constant=lambda value:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
        except (ValueError,UnicodeError,RecursionError) as error:
            raise Invalid('invalid JSON control request') from error
        if type(request) is not dict:
            raise Invalid('control request must be an object')
        return request,rest

    def receive(self,conn,rest,count,dest,model):
        pending=rest
        received=0
        with dest.open('wb') as out:
            while True:
                lines=pending.split(b'\n')
                pending=lines.pop()
                for row in lines:
                    if received>=count or len(row)!=self.install.input_width or set(row)-set(b'01xz'):
                        raise Invalid('input rows must match the interface width, alphabet and declared count')
                    out.write(row+b'\n')
                    received+=1
                if received==count:
                    if pending:
                        raise Invalid('extra data after the declared input')
                    return
                if len(pending)>self.install.input_width:
                    raise Invalid('input row exceeds the interface width')
                if self.stopping.is_set() or model.cancelled.is_set():
                    raise Cancelled('request cancelled')
                ready,_,_=select.select([conn],[],[],0.1)
                if not ready:
                    continue
                block=conn.recv(BUFFER_BYTES)
                if not block:
                    raise Cancelled('request disconnected')
                pending+=block

    @staticmethod
    def disconnected(conn):
        ready,_,_=select.select([conn],[],[],0)
        if not ready:
            return False
        try:
            data=conn.recv(1,socket.MSG_PEEK)
        except OSError:
            return True
        if data:
            raise Invalid('unexpected data after the declared input')
        return True

    def connection(self,conn):
        model=None
        operation=False
        attached=False
        close_after=False
        executing=False
        source=output=None
        try:
            with self.lock:
                self.connections.add(conn)
            request,rest=self.header(conn)
            op=request.get('op')
            if op in ('info','list'):
                if set(request)!={'op'} or rest:
                    raise Invalid('unexpected request fields or data')
                send(conn,{'ok':True,op:self.info() if op=='info' else self.models.entries()})
                return
            if op=='open':
                if set(request)!={'op'} or rest:
                    raise Invalid('unexpected request fields or data')
                model=self.models.create('session')
                close_after=True
                if not model.operation.acquire(blocking=False):
                    raise Busy('this chip already has an operation in progress')
                operation=True
                model.attach(conn);attached=True
                model.start()
                model.detach(conn);attached=False
                model.operation.release();operation=False
                send(conn,{'ok':True,**model.status()})
                close_after=False
                return
            if op=='close':
                if set(request)!={'op','token'} or rest:
                    raise Invalid('close requires only a token')
                model=self.models.get(request['token'])
                try:
                    complete=model.close()
                except BaseException:
                    logging.exception('owned native close failed')
                    complete=False
                send(conn,{'ok':complete,**model.status(),
                    **({} if complete else {'code':'cleanup_pending','error':'cleanup is pending; retry close with this token'})})
                return
            if op=='read':
                if set(request)!={'op','token'} or rest:
                    raise Invalid('read requires only a token')
                model=self.models.get(request['token'])
                if model.kind!='session':
                    raise Invalid('read requires a persistent session token')
            elif op in ('run','append'):
                wanted={'op','rows'} if op=='run' else {'op','rows','token'}
                if set(request)!=wanted or type(request.get('rows')) is not int or request['rows']<=0:
                    raise Invalid('a positive integer row count is required')
                model=self.models.create('run') if op=='run' else self.models.get(request['token'])
                close_after=op=='run'
                if op=='append' and model.kind!='session':
                    raise Invalid('append requires a persistent session token')
            else:
                raise Invalid('unknown operation')
            if not model.operation.acquire(blocking=False):
                raise Busy('this chip already has an operation in progress')
            operation=True
            if op in ('run','append') and (1+(model.rows+request['rows'])*25)*1000 > (1<<64)-1:
                raise Invalid('requested time exceeds the native timestamp encoding')
            model.attach(conn);attached=True
            if op=='read':
                result=model.read()
                model.detach(conn);attached=False
                model.operation.release();operation=False
                send(conn,{'ok':True,**result})
                return
            source,output=model.next_paths()
            with model.state_lock:
                model.check()
                model.state='uploading'
            send(conn,{'ok':True,'ready':True,'token':model.token})
            self.receive(conn,rest,request['rows'],source,model)
            executing=True
            result=model.replay(source,output,request['rows'],conn.sendall,
                    lambda:self.stopping.is_set() or self.disconnected(conn))
            model.detach(conn);attached=False
            if close_after:
                if not model.close():
                    raise RuntimeError('native completion cleanup is pending')
                close_after=False
            model.operation.release();operation=False
            send(conn,{'ok':True,**result})
        except Invalid as error:
            if executing:
                close_after=True
                model.cancelled.set()
            elif source is not None:
                source.unlink(missing_ok=True)
                output.unlink(missing_ok=True)
                with model.state_lock:
                    if not model.cancelled.is_set():
                        model.state='ready' if model.proc is not None else 'reserved'
            if attached:
                model.detach(conn);attached=False
            if operation:
                model.operation.release();operation=False
            if close_after and model is not None:
                try:
                    if model.close():close_after=False
                except BaseException:
                    logging.exception('invalid-request cleanup remains pending')
            extra={} if model is None or not model.cleanup_pending else {'token':model.token,'cleanup_pending':True,'state':model.status()['state']}
            self.error(conn,'invalid_request',str(error),**extra)
        except Busy as error:
            self.error(conn,'busy',str(error))
        except (Cancelled,BrokenPipeError,ConnectionResetError):
            close_after=model is not None
        except BaseException:
            logging.exception('private native operation failed')
            close_after=model is not None
            if model is not None:
                model.cancelled.set()
            if attached:
                model.detach(conn);attached=False
            if operation:
                model.operation.release();operation=False
            if close_after:
                try:
                    if model.close():close_after=False
                except BaseException:
                    logging.exception('failed-operation cleanup remains pending')
            extra={} if model is None or not model.cleanup_pending else {'token':model.token,'cleanup_pending':True,'state':model.status()['state']}
            self.error(conn,'reference_failure','reference operation failed',**extra)
        finally:
            if attached:
                model.detach(conn)
            if operation:
                model.operation.release()
            if close_after and model is not None:
                try:
                    model.close()
                except BaseException:
                    logging.exception('owned native cleanup remains pending')
            with self.lock:
                self.connections.discard(conn)
            conn.close()

    @staticmethod
    def error(conn,code,message,**fields):
        try:
            send(conn,{'ok':False,'code':code,'error':message,**fields})
        except OSError:
            pass

    def stop(self):
        self.stopping.set()
        for row in self.models.entries():
            try:
                self.models.get(row['token']).close()
            except BaseException:
                logging.exception('service stop cleanup remains pending')
        with self.lock:
            for conn in list(self.connections):
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',required=True)
    args=parser.parse_args()
    install=Installation(args.config)
    diagnostics=Path(install.config['diagnostics'])
    diagnostics.parent.mkdir(parents=True,exist_ok=True)
    handler=RotatingFileHandler(diagnostics,maxBytes=4<<20,backupCount=1)
    logging.basicConfig(level=logging.INFO,handlers=[handler])
    service=Service(install)
    path=Path(install.config['socket_path'])
    if path.exists():
        raise RuntimeError('socket already exists; recover the existing service first')
    class Handler(socketserver.BaseRequestHandler):
        def handle(self): service.connection(self.request)
    class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
        daemon_threads=False
        block_on_close=True
    server=Server(str(path),Handler)
    os.chmod(path,0o666)
    def interrupted(signum,frame):
        service.stop()
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,interrupted)
    signal.signal(signal.SIGINT,interrupted)
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        server.server_close()
        path.unlink(missing_ok=True)


if __name__=='__main__':
    main()
