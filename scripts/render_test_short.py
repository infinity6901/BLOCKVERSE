"""Deterministic headless Three.js short; requires Playwright Chromium and FFmpeg."""
import argparse, json, pathlib, subprocess, tempfile, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = "<!doctype html><meta charset=\"utf-8\"><script type=\"module\">\nPromise.all([import('/preview/vendor/three.module.js'),import('/preview/world.mjs'),import('/preview/keyframes.mjs')]).then(([T,{createActor,applyExpression},{sampleKeyframes:sample,samplePerformance}])=>{\nconst cfg=JSON.parse(document.getElementById('scene-data').textContent);\nconst scene=new T.Scene();scene.background=new T.Color(0x17233b);\nscene.add(new T.HemisphereLight(0xffffff,0x405070,2));\nconst sun=new T.DirectionalLight(0xffffff,3);sun.position.set(3,8,5);scene.add(sun);\nfor(const p of cfg.platforms){const m=new T.Mesh(new T.BoxGeometry(...p.size),new T.MeshStandardMaterial({color:p.color}));m.position.set(...p.position);scene.add(m);}\nconst actors=cfg.actors.map(a=>{const m=createActor();scene.add(m);return [a,m];});\nconst camera=new T.PerspectiveCamera(38,720/1280,.1,100);\nconst renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(720,1280);document.body.style.margin='0';document.body.appendChild(renderer.domElement);\nwindow.renderFrame=t=>{for(const [a,m] of actors){const v=sample(a.keys,t);m.position.set(...v.position);const perf=samplePerformance(a.actions,t);m.position.y+=(v.jump||0)+perf.bounce;applyExpression(m,perf.expression);m.userData.arm.rotation.z=perf.wave;m.userData.leftLeg.rotation.x=perf.stride;m.userData.rightLeg.rotation.x=-perf.stride;}const v=sample(cfg.camera.keys,t);camera.position.set(...v.position);camera.lookAt(...v.target);renderer.render(scene,camera);};window.renderFrame(0);window.ready=true;\n}).catch(e=>{window.renderError=String(e);console.error(e);});\n</script><script id=\"scene-data\" type=\"application/json\">SCENE_DATA</script>"

class RenderHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] == '/':
            data = HTML.replace('SCENE_DATA', json.dumps(self.server.scene).replace('<', '\\u003c')).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()

def validate_scene(scene):
    def keys(value, name, camera=False):
        if not isinstance(value, list) or not value:
            raise ValueError(f'{name}: non-empty keys required')
        previous = -1
        for key in value:
            if not isinstance(key, dict):
                raise ValueError(f'{name}: key must be an object')
            t = key.get('time')
            if type(t) not in (int, float) or not previous < t <= 60:
                raise ValueError(f'{name}: key times must strictly increase within 0..60')
            previous = t
            for field in (('position', 'target') if camera else ('position',)):
                v = key.get(field)
                if not isinstance(v, list) or len(v) != 3 or any(type(x) not in (int, float) or not -1000 < x < 1000 for x in v):
                    raise ValueError(f'{name}: invalid {field}')
    if not isinstance(scene, dict) or not isinstance(scene.get('actors'), list) or not scene['actors']:
        raise ValueError('actors required')
    for i, actor in enumerate(scene['actors']):
        keys(actor.get('keys'), f'actor {i}')
        previous = 0
        for cue in actor.get('actions', []):
            start, end = cue.get('start'), cue.get('end')
            if type(start) not in (int,float) or type(end) not in (int,float) or not 0 <= start < end <= 60 or start < previous:
                raise ValueError(f'actor {i}: invalid action timing')
            if cue.get('type') not in ('walk','run','wave','idle') or cue.get('expression','neutral') not in ('neutral','happy','angry','shocked','sad'):
                raise ValueError(f'actor {i}: unsupported performance cue')
            previous = end
    keys(scene.get('camera', {}).get('keys'), 'camera', True)
    if not isinstance(scene.get('platforms'), list):
        raise ValueError('platforms must be a list')
    return scene

def main():
    from playwright.sync_api import sync_playwright
    p=argparse.ArgumentParser();p.add_argument('--scene',default='examples/cinematic_escape.json');p.add_argument('--output',default='dist/blockverse-test-001.mp4');p.add_argument('--fps',type=int,default=24);p.add_argument('--duration',type=int,default=12);a=p.parse_args()
    if not 1<=a.fps<=60 or not 1<=a.duration<=60: p.error('fps and duration must be 1..60')
    scene=validate_scene(json.loads((ROOT/a.scene).read_text(encoding='utf-8')))
    out=(ROOT/a.output).resolve();out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        handler=partial(RenderHandler,directory=str(ROOT))
        server=ThreadingHTTPServer(('127.0.0.1',0),handler)
        server.scene=scene
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-webgl','--enable-unsafe-swiftshader','--no-sandbox'])
                page=browser.new_page(viewport={'width':720,'height':1280},device_scale_factor=1)
                page.on('console',lambda msg: print(f'Browser {msg.type}: {msg.text}') if msg.type in ('warning','error') else None)
                page.on('pageerror',lambda err: print(f'Browser page error: {err}'))
                page.on('response',lambda res: print(f'HTTP {res.status}: {res.url}') if res.status>=400 else None)
                response=page.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='load')
                if response is None or not response.ok: raise RuntimeError(f'Render page failed: {response}')
                try:
                    page.wait_for_function('window.ready === true || Boolean(window.renderError)',timeout=30000)
                except Exception as exc:
                    raise RuntimeError(f'Render initialization timeout; WebGL={page.evaluate("Boolean(window.WebGLRenderingContext)")}; canvas={page.locator("canvas").count()}') from exc
                error=page.evaluate('window.renderError || null')
                if error: raise RuntimeError(f'Render initialization failed: {error}')
                canvas=page.locator('canvas')
                for i in range(a.fps*a.duration):
                    page.evaluate('(t)=>window.renderFrame(t)',i/a.fps)
                    canvas.screenshot(path=f'{tmp}/{i:05d}.png',animations='disabled')
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join()
        subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate',str(a.fps),'-i',f'{tmp}/%05d.png','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],check=True)
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,duration','-of','json',str(out)]))['streams'][0]
    assert (meta['width'],meta['height'])==(720,1280),meta
    assert int(meta['nb_read_frames'])==a.fps*a.duration,meta
    assert abs(float(meta['duration'])-a.duration)<.05,meta
    print(json.dumps(meta,indent=2))
if __name__=='__main__':main()
