"""Deterministic headless Three.js short; requires Playwright Chromium and FFmpeg."""
import argparse, json, pathlib, subprocess, tempfile, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = """<!doctype html><meta charset="utf-8"><script type="module">
Promise.all([import('/preview/vendor/three.module.js'), import('/preview/world.mjs')]).then(([T,{createActor}])=>{
const scene=new T.Scene();scene.background=new T.Color(0x17233b);
scene.add(new T.HemisphereLight(0xffffff,0x405070,2));
const sun=new T.DirectionalLight(0xffffff,3);sun.position.set(3,8,5);scene.add(sun);
const box=(x,y,z,c)=>new T.Mesh(new T.BoxGeometry(x,y,z),new T.MeshStandardMaterial({color:c}));
const platform=(x,y)=>{const m=box(3,.35,3,0x528c71);m.position.set(x,y,0);scene.add(m);return m;};
platform(-2,0);const target=platform(2,0);
const actor=createActor();actor.position.set(-2,.175,0);scene.add(actor);
const camera=new T.PerspectiveCamera(38,720/1280,.1,100);camera.position.set(0,5,14);camera.lookAt(0,0,0);
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setSize(720,1280);document.body.style.margin='0';document.body.appendChild(renderer.domElement);
window.renderFrame=(t)=>{
let x=-2,y=.175,fall=0;
if(t>=2&&t<4)x=-2+(t-2)*.45;
if(t>=4&&t<7){const p=(t-4)/3;x=-1.1+3.1*p;y+=3*Math.sin(Math.PI*p);}
if(t>=7){x=2;fall=Math.min(12,Math.pow(t-7,2)*1.2);y-=fall;}
target.position.y=t<7?0:-Math.min(12,Math.pow(t-7,2)*2);
actor.position.set(x,y,0);actor.rotation.z=t>=7?Math.min(2,(t-7)*1.5):0;
camera.position.y=5-fall*.65;camera.lookAt(0,-fall*.65,0);renderer.render(scene,camera);
};window.renderFrame(0);window.ready=true;
}).catch(e=>{window.renderError=String(e);console.error(e);});
</script>"""

class RenderHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] == '/':
            data = HTML.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='dist/blockverse-test-001.mp4');p.add_argument('--fps',type=int,default=24);p.add_argument('--duration',type=int,default=12);a=p.parse_args()
    if not 1<=a.fps<=60 or not 1<=a.duration<=60: p.error('fps and duration must be 1..60')
    out=(ROOT/a.output).resolve();out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        handler=partial(RenderHandler,directory=str(ROOT))
        server=ThreadingHTTPServer(('127.0.0.1',0),handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-webgl','--no-sandbox'])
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
