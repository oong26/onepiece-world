const assert=require('node:assert/strict');
// Supply TEST_URL and TEST_OWNER_TOKEN from the same disposable server.
function ownerPrompt() {
 const target = new URL(process.env.TEST_URL || 'about:blank');
 assert.ok(target.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(target.hostname),
           'Set TEST_URL to a disposable loopback server');
 const token = process.env.TEST_OWNER_TOKEN?.trim();
 delete process.env.TEST_OWNER_TOKEN;
 assert.ok(token, 'Set TEST_OWNER_TOKEN from the disposable server');
 return page => page.on('dialog', dialog => {
  if (dialog.type() === 'prompt' && new URL(page.url()).origin === target.origin &&
      dialog.message() === 'Paste the Owner token from the credential file shown at server startup.') {
   return dialog.accept(token);
  }
  return dialog.dismiss();
 });
}
module.exports = {ownerPrompt};

if (require.main === module) {
const handleDialogs = ownerPrompt();
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox']});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 handleDialogs(page);
 await page.goto(process.env.TEST_URL);
 await page.waitForFunction(()=>document.querySelector('#workspace')?.options.length>0);
 await page.evaluate(()=>location.hash='/world');await page.waitForSelector('#world',{state:'visible'});
 await page.waitForFunction(()=>document.querySelectorAll('#roster button').length===10);
 await page.selectOption('#workspace','freelance');await page.click('#manage');
 await page.waitForSelector('#workspaceList article');
 const card=page.locator('#workspaceList article').filter({hasText:'Freelance'}).first();
 await card.getByRole('button',{name:'Edit / Rename'}).click();
 await page.fill('#editName','Freelance Test');await page.click('#addRepo');
 await page.locator('#repos input').nth(0).fill('Test repository');
 await page.locator('#repos input').nth(1).fill(process.env.TEST_REPO||'/tmp');
 await page.check('#persistHistory');await page.locator('#workspaceForm button[type=submit]').click();
 await page.waitForFunction(()=>document.querySelector('#workspace').selectedOptions[0].textContent.includes('Freelance Test'));
 await page.evaluate(()=>location.hash='/missions');await page.waitForSelector('#missionTitle',{state:'visible'});
 await page.fill('#missionTitle','Browser check');await page.fill('#missionPrompt','Review test files');await page.click('#createMission');
 await page.waitForSelector('#missionList article');
 assert.ok((await page.locator('#missionList').innerText()).includes('Browser check'));
 await page.reload();await page.waitForSelector('#missionList article');
 assert.ok((await page.locator('#missionList').innerText()).includes('Browser check'));
 await page.evaluate(()=>location.hash='/world');await page.waitForSelector('#world',{state:'visible'});
 await page.click('#openDialogue');await page.waitForSelector('#dialoguePanel',{state:'visible'});
 await page.screenshot({path:process.env.SHOT_PATH||'/tmp/opw-browser-test.png'});
 assert.deepEqual(errors,[]);console.log('Browser integration passed: world, workspace migration/save, missions, reload, dialogue.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
}
