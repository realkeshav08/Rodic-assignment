// Rebuild with: node presentation/build.js (requires npm install pptxgenjs)
const pptxgen = require('pptxgenjs');
const pptx = new pptxgen();
pptx.layout = 'LAYOUT_WIDE';
pptx.author = 'Roadwise';
pptx.subject = 'Rodic Assignment 3 — Project document assistant';
pptx.title = 'Roadwise | Evidence before answers';
pptx.company = 'Roadwise';
pptx.lang = 'en-IN';
pptx.theme = {headFontFace:'Cambria', bodyFontFace:'Arial', lang:'en-IN'};
const C = {forest:'173D32', dark:'203D32', green:'27865B', mint:'92DEAD', pale:'E8F4EC', light:'F6F9F6', white:'FFFFFF', gray:'74897C', border:'D9E8DC', orange:'D8984D'};
const S = pptx.ShapeType;
const bg=(slide,color)=>slide.background={color};
const txt=(slide,text,x,y,w,h,size=18,color=C.dark,bold=false,extra={})=>slide.addText(text,{x,y,w,h,fontFace:bold?'Cambria':'Arial',fontSize:size,color,bold,margin:0,breakLine:false,fit:'shrink',isTextBox:true,...extra});
const rect=(slide,x,y,w,h,color,radius=.12,line=color)=>slide.addShape(S.roundRect,{x,y,w,h,rectRadius:radius,fill:{color},line:{color:line}});
const circle=(slide,x,y,w,h,color)=>slide.addShape(S.ellipse,{x,y,w,h,fill:{color},line:{color}});
const top=(slide,num,section,title,kicker)=>{
  txt(slide,`${String(num).padStart(2,'0')} / ${section.toUpperCase()}`, .68,.43,6,.25,10,C.green,true);
  txt(slide,title,.68,.84,11.9,.73,32,C.forest,true);
  if(kicker)txt(slide,kicker,.7,1.58,11.8,.42,15,C.gray);
};
const footer=(slide,num,dark=false)=>{txt(slide,'ROADWISE  ·  ASSIGNMENT 03',.68,7.08,5,.18,9,dark?'A8CBB4':C.gray,true);txt(slide,`${String(num).padStart(2,'0')} / 11`,11.65,7.08,.95,.18,9,dark?'A8CBB4':C.gray,true,{align:'right'});};
const card=(slide,x,y,w,h,number,title,body,fill=C.white)=>{rect(slide,x,y,w,h,fill,.13,fill===C.white?C.border:fill);circle(slide,x+.27,y+.27,.47,.47,C.pale);txt(slide,number,x+.27,y+.37,.47,.2,12,C.green,true,{align:'center'});txt(slide,title,x+.27,y+.93,w-.54,.48,20,C.forest,true);txt(slide,body,x+.27,y+1.49,w-.54,h-1.75,14,C.gray,false,{breakLine:false});};
pptx.defineSlideMaster({title:'LIGHT',background:{color:C.light},objects:[{text:{text:'roadwise',options:{x:11.36,y:.35,w:1.28,h:.3,fontFace:'Cambria',fontSize:14,bold:true,color:C.forest,margin:0,isTextBox:true}}}],slideNumber:{x:12.2,y:7.08,color:C.gray,fontSize:8}});
pptx.defineSlideMaster({title:'DARK',background:{color:C.forest},objects:[{text:{text:'roadwise',options:{x:11.36,y:.35,w:1.28,h:.3,fontFace:'Cambria',fontSize:14,bold:true,color:C.white,margin:0,isTextBox:true}}}],slideNumber:{x:12.2,y:7.08,color:'A8CBB4',fontSize:8}});

pptx.addSection({title:'The case'});
{
 const slide=pptx.addSlide({masterName:'DARK',sectionTitle:'The case'});
 circle(slide,8.55,1.25,4.7,4.7,'205A43');circle(slide,9.63,1.8,3.6,3.6,'276E4F');circle(slide,10.79,2.4,2.4,2.4,'379365');
 txt(slide,'RODIC · FULL STACK CASE STUDY',.8,.78,8,.24,11,C.mint,true);
 txt(slide,'Evidence before\nanswers.',.8,1.75,9.4,2.12,49,C.white,true,{breakLine:false});
 txt(slide,'A package-aware project document assistant with page-level citations and amendment precedence.',.83,4.39,7.4,1.0,19,'C7DDCD');
 rect(slide,.81,6.18,5.6,.48,'2E6D50');txt(slide,'ASSIGNMENT 03  /  ROADWISE',1.03,6.29,4.9,.2,10,C.white,true);
 footer(slide,1,true);
  slide.addNotes('Introduce Variant C, selected because no variant was assigned. The 25 PDFs are generated fictional sample documents, not Rodic Day-0 files.');
}
{
 const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'The case'});top(slide,2,'The case','The right answer depends on the right document','A PDF search box is not enough for engineering decisions.');
  card(slide,.7,2.3,3.8,3.35,'01','600+ page target','Clauses, quality tables, circulars, scanned pages and minutes are hard to navigate.');
 card(slide,4.75,2.3,3.8,3.35,'02','Rules change','A newer circular can amend an older specification; dates matter.');
 card(slide,8.8,2.3,3.8,3.35,'03','Access varies','Package-restricted minutes must never reach another engineer’s retrieval context.');
 rect(slide,.7,6.05,11.9,.54,C.pale);txt(slide,'PRODUCT PROMISE   A source passage for every factual claim — or an explicit “not found.”',.94,6.18,11.4,.24,13,C.green,true);footer(slide,2);
}
pptx.addSection({title:'Design'});
{
  const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Design'});top(slide,3,'Design','One container. A visible evidence pipeline.','FastAPI + SQLite FTS5 + PyMuPDF + Tesseract + four-model Gemini cascade');
 const labels=[['01','PDF upload','Admin metadata + file'],['02','Background index','Text, tables, OCR'],['03','SQL retrieval','Package + date filter'],['04','Rule resolution','Exact clause + circular'],['05','Cited answer','Source text + page']];
 labels.forEach((item,i)=>{let x=.72+i*2.54;rect(slide,x,2.4,2.28,2.6,i===2?C.forest:C.white);txt(slide,item[0],x+.21,2.67,.5,.35,21,i===2?C.mint:C.green,true);txt(slide,item[1],x+.21,3.27,1.9,.55,17,i===2?C.white:C.forest,true);txt(slide,item[2],x+.21,4.09,1.89,.65,12,i===2?'C9DED0':C.gray);if(i<4)txt(slide,'→',x+2.3,3.4,.26,.5,18,C.green,true)});
  rect(slide,1.03,5.58,11.25,.76,C.pale);txt(slide,'GEMINI 3.8 → 3.6 → 3.5 LITE → 4 HYDROGEN → EXTRACTIVE FALLBACK. IDs ARE VALIDATED.',1.35,5.84,10.8,.25,12,C.green,true);footer(slide,3);
}
{
 const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Design'});top(slide,4,'Design','Indexing keeps the provenance intact','A corrected upload removes old text and PDF access before the replacement is queued.');
 const rows=[['DOCUMENT','logical ID · version · dates · package · amendment metadata · status'],['CHUNK','document ID · 1-based page · clause · text · table flag'],['SEARCH','FTS5 row ID → chunk → permitted, active document'],['AUDITABLE CHAT','conversation · user message · answer · used source IDs · feedback']];
 rows.forEach((r,i)=>{rect(slide,.85,2.18+i*.97,11.55,.76,i%2?C.white:C.pale);txt(slide,r[0],1.1,2.38+i*.97,2.25,.31,15,C.green,true);txt(slide,r[1],3.38,2.37+i*.97,8.5,.33,14,C.dark)});
 txt(slide,'QUEUED  →  PROCESSING  →  READY / FAILED',1.14,6.31,8,.27,15,C.forest,true);footer(slide,4);
}
{
 const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Design'});top(slide,5,'Design','Permissions live inside retrieval','The SQL query filters the candidate set before passages reach the answer builder.');
 rect(slide,.82,2.23,7.3,3.75,C.forest);txt(slide,'SQL-SCOPED SEARCH',1.2,2.61,5,.3,12,C.mint,true);txt(slide,"FTS match\n  + active version\n  + effective date ≤ as-on\n  + (global OR assigned package)",1.2,3.21,6.22,2.2,20,C.white,false,{fontFace:'Courier New',breakLine:false});
 card(slide,8.45,2.23,3.8,3.75,'✓','Independent gates','PDF, page image, passage, document list and feedback endpoints each authorize the caller.');
 txt(slide,'PKG-1 engineer → PKG-2 minutes: no passage, no source metadata, direct PDF 404.',1.0,6.38,11.5,.28,14,C.green,true);footer(slide,5);
}
{
  const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Design'});top(slide,6,'Design','Variant C: the rule depends on the as-on date','The circular names its target document, clause and effective date.');
 rect(slide,.8,2.25,5.32,2.64,C.white);txt(slide,'SPECIFICATION · 4.12.3',1.15,2.66,4.6,.34,16,C.forest,true);txt(slide,'Original: one field-density test\nper 500 m².',1.15,3.37,4.55,1.1,20,C.gray);rect(slide,7.18,2.25,5.32,2.64,C.pale);txt(slide,'CIRCULAR 07 · EFFECTIVE 01 MAR',7.54,2.66,4.65,.34,16,C.green,true);txt(slide,'Amended: one field-density test\nper 250 m².',7.54,3.37,4.55,1.1,20,C.dark);
 txt(slide,'→',6.25,3.14,.75,.55,32,C.green,true,{align:'center'});rect(slide,2.2,5.43,8.91,.85,C.forest);txt(slide,'As on 01 Feb 2025 → original  /  As on 01 Apr 2025 → circular + original',2.5,5.7,8.3,.3,14,C.white,true);footer(slide,6);
}
pptx.addSection({title:'Experience'});
{
 const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Experience'});top(slide,7,'Experience','Every citation opens the exact page','The passage is retrieved, cited and highlighted in the protected page viewer.');
 rect(slide,.78,2.26,6.85,3.89,C.white);txt(slide,'QUESTION',1.12,2.58,2.5,.25,11,C.green,true);txt(slide,'What changed in clause 4.12.3?',1.12,2.97,5.95,.54,20,C.dark,true);rect(slide,1.13,3.71,5.97,1.43,C.pale);txt(slide,'“...one field density test per 250 square metres...”\n[Circular 07, page 1]',1.4,3.96,5.5,.93,15,C.dark);
 rect(slide,8.02,2.26,4.45,3.89,'DFEAE2');rect(slide,8.75,2.57,3.04,3.2,C.white);rect(slide,9.12,3.38,2.45,.44,'F5E3A4');txt(slide,'PDF / p. 01',9.16,2.84,2.34,.25,11,C.gray,true);txt(slide,'highlighted source',9.16,3.48,2.3,.25,10,C.forest,true);txt(slide,'No evidence?  The assistant refuses and shows the closest permitted passages.',1.06,6.4,11.3,.27,14,C.green,true);footer(slide,7);
}
{
 const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Experience'});top(slide,8,'Experience','Four adversarial checks shape the demo','The panel’s scenarios are first-class product flows.');
 const items=[['AMENDMENT','Original clause + latest circular, dual citation'],['RESTRICTED MINUTES','PKG-1 user cannot retrieve PKG-2 content'],['SCANNED + TABLE','OCR image-only page; table row shown with header'],['CORRECTED UPLOAD','Old FTS rows and old PDF disappear atomically']];
 items.forEach((item,i)=>{const x=.8+(i%2)*6.12,y=2.24+Math.floor(i/2)*1.72;rect(slide,x,y,5.72,1.42,i===0?C.pale:C.white);circle(slide,x+.25,y+.36,.62,.62,i===0?C.green:C.pale);txt(slide,String(i+1),x+.25,y+.51,.62,.22,13,i===0?C.white:C.green,true,{align:'center'});txt(slide,item[0],x+1.11,y+.31,4.2,.34,16,C.forest,true);txt(slide,item[1],x+1.11,y+.75,4.29,.46,12,C.gray)});
 rect(slide,.84,6.11,11.65,.48,C.forest);txt(slide,'Additional checks: no-answer, follow-up context, effective-date selection, direct API probes.',1.07,6.25,11.2,.23,12,C.white,true);footer(slide,8);
}
pptx.addSection({title:'Evidence'});
{
  const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Evidence'});top(slide,9,'Evidence','44 reproducible questions; 100% in Docker','25 synthetic PDFs; every question names a user, document and 1-based PDF page.');
  const chartOptions={x:.82,y:2.16,w:7.15,h:3.8,catAxisLabelColor:C.gray,valAxisLabelColor:C.gray,valGridLine:{color:'DDE9DF',size:1},showLegend:false,showValue:true,dataLabelPosition:'outEnd',chartColors:[C.green],valAxisMinVal:0,valAxisMaxVal:50,valAxisMajorUnit:10,showTitle:false,showCatName:false};
  slide.addChart(pptx.ChartType.bar,[{name:'Hit count',labels:['Top-5 page recall','Answer cited page'],values:[44,44]}],chartOptions);
  rect(slide,8.35,2.4,3.85,2.88,C.forest);txt(slide,'44 / 44',8.67,2.78,3.2,.85,40,C.white,true);txt(slide,'for both measures',8.7,3.67,3.0,.37,16,C.mint);txt(slide,'Verified with real OCR in Docker.',8.7,4.32,3.0,.5,12,'C3D9C8');
  txt(slide,'Synthetic documents are short; this score is a demo benchmark, not an estimate on unseen Rodic PDFs.',.91,6.2,11.5,.43,13,C.gray);footer(slide,9);
}
{
  const slide=pptx.addSlide({masterName:'LIGHT',sectionTitle:'Evidence'});top(slide,10,'Evidence','Tests target the rules that can silently fail','Fifteen tests, a browser smoke test and five live Gemini cases pass.');
  const tests=[['01','Clause, measurement and table chunking'],['02','SQL access filter + direct API denial'],['03','Variant C: date snapshots + amendments'],['04','Two scans, no-answer + follow-up'],['05','Replacement removes old indexed text'],['06','Four-model cascade + SSE + feedback']];
 tests.forEach((t,i)=>{let x=.8+(i%2)*6.12,y=2.25+Math.floor(i/2)*1.21;rect(slide,x,y,5.68,.95,C.white);circle(slide,x+.23,y+.28,.38,.38,C.pale);txt(slide,'✓',x+.31,y+.31,.23,.19,10,C.green,true);txt(slide,t[1],x+.78,y+.31,4.51,.36,14,C.dark,true)});
 txt(slide,'Commands  ·  docker compose exec assistant python -m pytest -q\n                 docker compose exec assistant python -m evaluation.run',1.0,6.23,11.28,.53,12,C.green,false,{fontFace:'Courier New'});footer(slide,10);
}
pptx.addSection({title:'Close'});
{
  const slide=pptx.addSlide({masterName:'DARK',sectionTitle:'Close'});txt(slide,'11 / READY FOR THE LIVE CHANGE',.8,.65,8,.25,11,C.mint,true);txt(slide,'Trace it. Test it.\nThen trust it.',.8,1.48,10.9,2.0,46,C.white,true);txt(slide,'Variant C demo: one-command app, 25 synthetic PDFs, 44-case evaluation, live Gemini cascade and guarded citations.',.83,4.24,8.6,1.0,18,'C4DDCD');rect(slide,.81,5.83,11.8,.66,'286D4F');txt(slide,'NEXT: capture the 3–5 minute live recording and publish the repository URL.',1.12,6.03,11.15,.28,12,C.white,true);footer(slide,11,true);
  slide.addNotes('The app is tested on a fictional corpus because Rodic PDFs were not supplied. Variant C is the explicit assumption. The live recording and repository URL are submission steps.');
}

pptx.writeFile({fileName:'Roadwise_Assignment3.pptx'});
