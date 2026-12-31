const assert=require('node:assert/strict');
const handleDialogs = require('./browser.cjs').ownerPrompt();
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[],terminalRequests=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.url().endsWith('/api/terminal'))terminalRequests.push(r.postDataJSON());});
  handleDialogs(page);
  await page.goto(new URL('/#/world', process.env.TEST_URL).href);
  await page.click('#openDialogue');
  await page.waitForFunction(()=>document.querySelector('#conversationPicker').value==='t1');
  assert.equal(await page.locator('#terminalMode').innerText(),'Live terminal');
  assert.equal(await page.locator('#terminalMode').isEnabled(),true);
  for(const workspace of ['personal','freelance']){
   await page.selectOption('#workspace',workspace);
   if(!await page.locator('#dialoguePanel').isVisible())await page.click('#openDialogue');
   await page.waitForFunction(()=>document.querySelector('#conversationPicker').value.startsWith('captain-'));
   await page.waitForFunction(()=>document.querySelector('#terminalMode').textContent==='Live run log');
   await page.locator('#terminalMode').click();
   await page.waitForSelector('#runLogPane',{state:'visible'});
   await page.waitForFunction(name=>document.querySelector('#runLog').textContent.includes(name+' fixture response'),workspace);
   assert.equal(await page.locator('#liveTerminalPane').isVisible(),false);
   assert.equal(await page.locator('#connectTerminal').isEnabled(),false);
   assert.equal(await page.locator('#runLog').innerText().includes((workspace==='personal'?'freelance':'personal')+' fixture response'),false);
   await page.locator('#chatMode').click();
   await page.waitForSelector('#chatPane',{state:'visible'});
   await page.waitForFunction(()=>!document.querySelector('#send').disabled);
  }
  assert.deepEqual(terminalRequests,[]);
  assert.deepEqual(errors,[]);
  console.log('Managed run logs: Office interactive terminal preserved; Personal and Freelance read-only logs, no scope leakage or raw terminal attachment.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
