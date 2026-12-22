// Offline proof renderer for a self-contained GLB, with the model's saved cameras.
// Run only with trusted local modules. No package downloads or external model resources.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';

const [file, out, libs, px = '1600', ...selected] = process.argv.slice(2);
if (!libs || !/^\d+$/.test(px) || +px < 320 || +px > 4096) {
  console.error('node render_views.mjs scene.glb NEW_DIR TRUSTED_NODE_MODULES [width 320..4096] [camera ...]');
  process.exit(2);
}
const source = fs.readFileSync(file);
if (source.length < 20 || source.toString('ascii', 0, 4) !== 'glTF' || source.readUInt32LE(4) !== 2 ||
    source.readUInt32LE(8) !== source.length || source.toString('ascii',16,20) !== 'JSON')
  throw Error('需要二进制 GLB 2.0');
const doc = JSON.parse(source.toString('utf8',20,20+source.readUInt32LE(12)));
if (!doc.cameras?.length || doc.buffers?.length !== 1 || doc.buffers[0].uri != null ||
    doc.images?.some(x => x.uri != null || !Number.isInteger(x.bufferView)))
  throw Error('需要已保存相机和内嵌缓冲区、贴图的模型');
if (fs.existsSync(out)) throw Error('请指定新的输出目录，以免混入上次出图');
const require = createRequire(import.meta.url);
const modules = path.resolve(libs);
const {chromium} = require(path.join(modules, 'playwright'));
const local = new Map([
  ['/three.js','build/three.module.js'],
  ['/loaders/GLTFLoader.js','examples/jsm/loaders/GLTFLoader.js'],
  ['/utils/BufferGeometryUtils.js','examples/jsm/utils/BufferGeometryUtils.js']
].map(([k,v])=>[k,fs.readFileSync(path.join(modules,'three',v))]));
const browser = await chromium.launch({
  executablePath:process.env.AOYI_CHROME || undefined, headless:true,
  args:['--disable-background-networking','--disable-sync','--use-angle=swiftshader','--enable-unsafe-swiftshader']
});
try {
  const page = await browser.newPage({serviceWorkers:'block'});
  // Virtual origin only. Serve a fixed in-memory allowlist, without starting a server.
  const base = 'https://model.invalid';
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== base) return route.abort();
    if (url.pathname === '/') return route.fulfill({contentType:'text/html',
      body:'<script type="importmap">{"imports":{"three":"/three.js"}}</script>'});
    if (url.pathname === '/scene.glb') return route.fulfill({body:source,contentType:'model/gltf-binary'});
    const body = local.get(url.pathname);
    return body ? route.fulfill({body,contentType:'application/javascript'}) : route.abort();
  });
  await page.goto(base+'/');
  const cameras = await page.evaluate(async ({px, selected})=>{
    const T = await import('three');
    const {GLTFLoader} = await import('/loaders/GLTFLoader.js');
    const scene = new T.Scene();
    scene.add((await new GLTFLoader().loadAsync('/scene.glb')).scene);
    const cameras=[], materials=new Map(), anchors=[];
    scene.updateMatrixWorld(true);
    scene.traverse(o=>{
      if(o.isCamera) cameras.push(o);
      if(o.name.startsWith('LIGHT_')) anchors.push(o.getWorldPosition(new T.Vector3()));
      if(!o.isMesh) return;
      const list = Array.isArray(o.material) ? o.material : [o.material];
      o.receiveShadow=true;
      o.castShadow=!list.some(m=>m.transparent && m.alphaTest===0);
      for(const m of list){
        if(m.map) m.map.anisotropy=8;
        if(m.emissive) materials.set(m,m.emissiveIntensity);
      }
    });
    const names=cameras.map(c=>c.name);
    if(!names.length || new Set(names).size!==names.length || names.some(n=>!/^[a-z][a-z0-9_-]{0,47}$/i.test(n))
       || new Set(names.map(n=>n.toLowerCase())).size!==names.length ||
       selected.some(n=>!names.includes(n))) throw Error('请检查相机名和指定机位 '+JSON.stringify(names));
    const box=new T.Box3().setFromObject(scene), center=box.getCenter(new T.Vector3());
    const size=box.getSize(new T.Vector3()), span=Math.max(size.x,size.z,size.y);
    if(!Number.isFinite(span)||span<=0) throw Error('空场景或不合法的场景尺度');
    const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
    renderer.toneMapping=T.ACESFilmicToneMapping;
    renderer.toneMappingExposure=1.09;
    renderer.shadowMap.enabled=true;
    renderer.shadowMap.type=T.PCFSoftShadowMap;
    renderer.outputColorSpace=T.SRGBColorSpace;
    const sky=new T.HemisphereLight(0xfffaf1,0xffddce,1.66);
    const sun=new T.DirectionalLight(0xffe4c1,2.2), rim=new T.DirectionalLight(0xe3f3ff,1);
    scene.add(sky,sun,sun.target,rim);
    sun.target.position.copy(center);
    sun.position.copy(center).addScaledVector(new T.Vector3(-.59,1,.52),span);
    rim.position.set(.6,.7,-1);
    sun.castShadow=true;
    sun.shadow.mapSize.set(2048,2048);
    const edge=span*.77;
    Object.assign(sun.shadow.camera,{left:-edge,right:edge,top:edge,bottom:-edge,near:.01*span,far:3*span});
    sun.shadow.camera.updateProjectionMatrix();
    sun.shadow.normalBias=span*.00036;
    sun.shadow.bias=-.00012;
    const accents=anchors.slice(0,8).map(p=>{
      const lamp=new T.PointLight(0xff973c,0,.34*span,2);
      lamp.position.copy(p);scene.add(lamp);return lamp;
    });
    // Softbox reflections for metal, independent of the background and stored textures.
    const env=document.createElement('canvas');env.width=512;env.height=256;
    const ctx=env.getContext('2d'),g=ctx.createLinearGradient(0,0,0,256);
    ['#e8f5ff','#d3dfed','#fff0d1','#574034','#e7b68b'].forEach((v,i)=>g.addColorStop(i/4,v));
    ctx.fillStyle=g;ctx.fillRect(0,0,512,256);
    for(let i=0;i<5;i++){
      ctx.fillStyle=i%2?'#48342d':'#fff6ec';ctx.fillRect(i*113,42,26,122);
    }
    const tex=new T.CanvasTexture(env);
    tex.mapping=T.EquirectangularReflectionMapping;tex.colorSpace=T.SRGBColorSpace;
    scene.environment=tex;
    const floor=new T.Mesh(new T.PlaneGeometry(span*110,span*110),new T.MeshStandardMaterial({roughness:.93}));
    floor.rotation.x=-Math.PI/2;
    floor.position.set(center.x,box.min.y-span*.00012,center.z);
    floor.receiveShadow=true;
    scene.add(floor);
    window.draw=(name)=>{
      const c=cameras.find(c=>c.name===name), night=/^night($|_)/i.test(name);
      const plan=/^plan($|_)/i.test(name);
      const ratio=c.isPerspectiveCamera ? c.aspect : (c.right-c.left)/(c.top-c.bottom);
      if(!(ratio>=.4 && ratio<=4)) throw Error('请复核相机宽高比');
      renderer.setSize(px,Math.round(px/ratio));
      scene.background=new T.Color(night?0x10182f:plan?0xffffff:0xebe1d8);
      floor.visible=!plan;
      floor.material.color.set(night?0x242c45:0xb8afaa);
      scene.fog=plan?null:new T.Fog(scene.background,span*1.52,span*3.25);
      sky.intensity=night?.44:1.12;
      sky.color.set(night?0x8faaff:0xfffaf1);
      sky.groundColor.set(night?0xae6883:0xffddce);
      sun.intensity=plan?0:night?.4:1.64;
      sun.color.set(night?0xb1caff:0xffe4c1);
      rim.intensity=night?.86:.75;
      rim.color.set(night?0x81a4ff:0xe3f3ff);
      accents.forEach(l=>l.intensity=night?span*span*.021:0);
      for(const [m,init] of materials){
        m.envMapIntensity=night?.10:.27;
        m.emissiveIntensity=init*(night?1.18:.16);
      }
      renderer.render(scene,c);
      return renderer.domElement.toDataURL('image/png').split(',')[1];
    };
    return cameras.filter(c=>!selected.length||selected.includes(c.name)).map(c=>({
      name:c.name, transform:c.matrixWorld.toArray(),projection:c.projectionMatrix.toArray()
    }));
  },{px:+px,selected});
  fs.mkdirSync(out);
  const hash=data=>createHash('sha256').update(data).digest('hex');
  for(const cam of cameras){
    const png=Buffer.from(await page.evaluate(n=>window.draw(n),cam.name),'base64');
    cam.sha256=hash(png);
    fs.writeFileSync(path.join(out,cam.name+'.png'),png,{flag:'wx'});
    console.log(cam.name,png.length);
  }
  fs.writeFileSync(path.join(out,'render.json'),JSON.stringify({source:hash(source),width:+px,cameras},null,2),{flag:'wx'});
} finally {
  await browser.close();
}
