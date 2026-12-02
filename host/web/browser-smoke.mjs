/* Optional browser API/UI qualification. Install Playwright and its browsers.
 * Run: node host/web/browser-smoke.mjs [URL] [output-directory]
 * With no URL, starts a temporary loopback server for this invocation.
 */
import {createRequire} from 'node:module';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {createServer} from 'node:http';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url);
const playwrightPath=process.env.SPATIALCAP_PLAYWRIGHT??'playwright';
const {chromium,firefox}=require(playwrightPath);
const url=process.argv[2]??'http://127.0.0.1:8765/host/web/';
const output=resolve(process.argv[3]??'artifacts/browser-smoke');await mkdir(output,{recursive:true});
const repository=resolve(fileURLToPath(new URL('../../',import.meta.url)));
const server=!process.argv[2]?createServer(async(req,res)=>{
  try{const pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname),path=resolve(repository,'.'+pathname+(pathname.endsWith('/')?'index.html':''));
    if(!path.startsWith(repository+'/')){res.writeHead(403);res.end();return;}
    const body=await readFile(path),type=path.endsWith('.js')?'text/javascript':path.endsWith('.css')?'text/css':path.endsWith('.html')?'text/html':'application/octet-stream';res.writeHead(200,{'Content-Type':type});res.end(body);
  }catch{res.writeHead(404);res.end();}
}):null;
if(server)await new Promise(resolve=>server.listen(8765,'127.0.0.1',resolve));
const results=[];
try{
for(const [name,type] of [['chromium',chromium],['firefox',firefox]]) {
  if(process.env.SPATIALCAP_BROWSERS&&!process.env.SPATIALCAP_BROWSERS.split(',').includes(name))continue;
  const executablePath=process.env[name==='chromium'?'SPATIALCAP_CHROMIUM':'SPATIALCAP_FIREFOX'];
  const browser=await type.launch({headless:true,...(executablePath?{executablePath}:{})});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto(url);await page.waitForFunction(()=>window.spatialcap?.snapshot().control?.active);
    assert.equal(await page.locator('[data-mode]').count(),6);
    for(const instrument of ['vector-theremin','field-resonator','orbital-hand','spatial-swarm','gesture-memory','direct-electrode']){
      await page.locator(`[data-mode="${instrument}"]`).click();assert.equal(await page.evaluate(()=>window.spatialcap.snapshot().mode),instrument);
    }
    await page.locator('#audioStart').click();
    try{await page.waitForFunction(()=>window.spatialcap.snapshot().audioOn,{},{timeout:10000});}
    catch(error){console.error(name,await page.locator('#sessionStatus').textContent(),await page.evaluate(()=>window.spatialcap.snapshot()));throw error;}
    for(const [geometry,count] of [['FIELD-1',1],['LINE-7',7],['FIELD-3D',8],['FIELD-DUAL',10],['FIELD-13',13],['FIELD-7',7]]){
      await page.selectOption('#geometry',geometry);assert.equal(await page.locator('#channels .channel').count(),count);
    }
    await page.locator('#stage').click({position:{x:350,y:200}});await page.keyboard.press('ArrowRight');
    await page.locator('#record').click();await page.waitForFunction(()=>window.spatialcap.snapshot().captured>=8);
    await page.locator('#record').click();
    const rawDownload=page.waitForEvent('download');await page.locator('#downloadRaw').click();const raw=await rawDownload;await raw.saveAs(resolve(output,'raw.ndjson'));
    const manifestDownload=page.waitForEvent('download');await page.locator('#downloadManifest').click();const manifest=await manifestDownload;await manifest.saveAs(resolve(output,'manifest.json'));
    const truthDownload=page.waitForEvent('download');await page.locator('#downloadTruth').click();const truth=await truthDownload;await truth.saveAs(resolve(output,'truth.ndjson'));
    await page.locator('#import').click();await page.setInputFiles('#manifestFile',resolve(output,'manifest.json'));await page.setInputFiles('#rawFile',resolve(output,'raw.ndjson'));await page.locator('#loadReplay').click();
    await page.waitForFunction(()=>window.spatialcap.snapshot().replay!==null);assert.equal(await page.locator('#importDialog').isVisible(),false);
    const metadata=JSON.parse(await readFile(resolve(output,'manifest.json'),'utf8'));metadata.raw_sha256='0'.repeat(64);await writeFile(resolve(output,'bad-manifest.json'),JSON.stringify(metadata));
    await page.locator('#import').click();await page.setInputFiles('#manifestFile',resolve(output,'bad-manifest.json'));await page.locator('#loadReplay').click();await page.waitForFunction(()=>document.getElementById('importError').textContent.includes('SHA256 mismatch'));await page.locator('.close-dialog').click();
    await page.locator('#live').click();await page.locator('#demo').click();await page.locator('#audioStart').click();
    await page.screenshot({path:resolve(output,`${name}-desktop.png`),fullPage:true});
    await page.setViewportSize({width:390,height:844});await page.screenshot({path:resolve(output,`${name}-mobile.png`),fullPage:true});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.locator('#panic').click();assert.equal(await page.evaluate(()=>window.spatialcap.snapshot().audioOn),false);
    await page.setViewportSize({width:1440,height:1000});
    await page.goto(new URL('expressive/',url).href);
    await page.waitForFunction(()=>window.spatialcapExpressive?.snapshot().active);
    await page.locator('#enable').click();
    await page.waitForFunction(()=>window.spatialcapExpressive.snapshot().audioOn&&window.spatialcapExpressive.snapshot().peak>.0005,{},{timeout:12000});
    for(const mode of ['field-choir','spatial-resonator','phase-field','gesture-loom','electrode-organism','field-granular']){
      await page.selectOption('#mode',mode);assert.equal(await page.evaluate(()=>window.spatialcapExpressive.snapshot().mode),mode);
    }
    await page.selectOption('#mapping','centroid');await page.selectOption('#preset','dual');await page.selectOption('#missing','2');
    await page.locator('#record').click();await page.waitForFunction(()=>window.spatialcapExpressive.snapshot().captured>=12);await page.locator('#record').click();
    const expressWav=page.waitForEvent('download');await page.locator('#wav').click();await (await expressWav).saveAs(resolve(output,name+'-expressive.wav'));
    await page.locator('#replay').click();await page.waitForFunction(()=>!window.spatialcapExpressive.snapshot().replaying);
    await page.screenshot({path:resolve(output,name+'-expressive.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.locator('#panic').click();assert.equal(await page.evaluate(()=>window.spatialcapExpressive.snapshot().audioOn),false);
    assert.deepEqual(errors,[]);results.push({browser:name,version:browser.version(),status:'PASS',checks:'six instruments; six layouts; AudioWorklet start; pointer/keyboard; capture; digest-verified replay; tamper rejection; mobile overflow; panic; expressive AudioWorklet peak; six new modes; field capture/replay; WAV download',audio_backend:process.env.SPATIALCAP_AUDIO_SINK??'host test sink; no acoustic qualification',physical_audio:'NOT RUN'});
    await writeFile(resolve(output,'results.json'),JSON.stringify(results,null,2)+'\n');
  }finally{await browser.close();}
}
await writeFile(resolve(output,'results.json'),JSON.stringify(results,null,2)+'\n');console.log(JSON.stringify(results,null,2));
}finally{if(server)await new Promise(resolve=>server.close(resolve));}
