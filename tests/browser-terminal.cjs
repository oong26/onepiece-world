const assert=require('node:assert/strict');
const handleDialogs = require('./browser.cjs').ownerPrompt();
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const keys=[];
  page.on('request',req=>{if(req.method()==='POST'&&req.url().endsWith('/api/session')){const q=req.postDataJSON();if(q.action==='key')keys.push(q);}});
  handleDialogs(page);
  await page.goto(new URL('/#/world', process.env.TEST_URL).href);
  await page.waitForSelector('#world',{state:'visible'});
  await page.click('#openDialogue');
  await page.waitForSelector('#terminalControls',{state:'visible'});
  await page.waitForFunction(()=>document.querySelector('#reply').textContent.includes('Trust this folder?'));
  assert.equal(await page.locator('#send').isDisabled(),true);
  await page.locator('[data-key="down"]').click();
  await page.waitForFunction(()=>document.querySelector('#reply').textContent.includes('❯ Yes'));
  assert.equal(keys.length,1);
  assert.equal(keys[0].conversation,'t42');
  await page.locator('#terminalKeyboard').focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(()=>document.querySelector('#sessionStatus').textContent.includes('idle'));
  await page.waitForFunction(()=>!document.querySelector('#send').disabled);
  assert.deepEqual(keys.map(q=>q.key),['down','enter']);
  assert.deepEqual(errors,[]);
  console.log('Chromium terminal input: blocked screen, explicit Down, keyboard Enter, normal prompt restored, no browser errors.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
