// Generate the vector drawings from the numeric series in inputs/.
// Run with Node.js 18+ and Inkscape 1.2+ from this directory.
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
process.chdir(fileURLToPath(new URL('.',import.meta.url)));
for(const dir of ['svg','pdf']) fs.mkdirSync(dir,{recursive:true});
const read=n=>JSON.parse(fs.readFileSync('inputs/'+n+'.json','utf8'));
const W=510, ink='#172D3D', muted='#495D6C', grid='#DDE4E8', rule='#ADBCC4',
      blue='#155C78', brick='#A64A24', line='#90A6B1', pale='#F2F6F8',
      white='#FFFFFF', green='#226955';
const N=n=>+n.toFixed(5);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
let code=[],H;
function begin(h,title){
  H=h;
  code=['<svg xmlns="http://www.w3.org/2000/svg" width="510pt" height="'+h+'pt" viewBox="0 0 510 '+h+'">',
        '<title>'+esc(title)+'</title>','<g font-family="IBM Plex Sans, sans-serif" fill="'+ink+'">'];
  rect(0,0,W,h,white);
}
function end(name){
  code.push('</g></svg>');
  const path='svg/'+name+'.svg'; fs.writeFileSync(path,code.join('\n')+'\n');
  execFileSync('inkscape',[path,'--export-type=pdf','--export-area-page','--export-filename=pdf/'+name+'.pdf','--export-pdf-version=1.5'],{stdio:'inherit'});
}
function text(x,y,s,size=10,color=ink,anchor='start',bold=false,turn=0){
  code.push('<text x="'+N(x)+'" y="'+N(y)+'" font-size="'+size+'" text-anchor="'+anchor+'" fill="'+color+'"'+(bold?' font-weight="bold"':'')+(turn?' transform="rotate('+turn+' '+N(x)+' '+N(y)+')"':'')+'>'+esc(s)+'</text>');
}
function mid(x,y,s,z=10,c=ink,bold=false){text(x,y,s,z,c,'middle',bold)}
function right(x,y,s,z=10,c=ink,bold=false){text(x,y,s,z,c,'end',bold)}
function rect(x,y,w,h,c,stroke='none',sw=0.7){
  code.push('<rect x="'+N(x)+'" y="'+N(y)+'" width="'+N(w)+'" height="'+N(h)+'" fill="'+c+'" stroke="'+stroke+'" stroke-width="'+sw+'"/>');
}
function path(d,c=ink,sw=1,f='none',dash=''){
  code.push('<path d="'+d+'" stroke="'+c+'" stroke-width="'+sw+'" stroke-linejoin="round" fill="'+f+'"'+(dash?' stroke-dasharray="'+dash+'"':'')+'/>');
}
function lineTo(x,y,u,v,c=rule,sw=.7,dash=''){path('M '+N(x)+' '+N(y)+' L '+N(u)+' '+N(v),c,sw,'none',dash)}
function dot(x,y,r=3,c=blue,fill=c,sw=0.7){
  code.push('<circle cx="'+N(x)+'" cy="'+N(y)+'" r="'+r+'" fill="'+fill+'" stroke="'+c+'" stroke-width="'+sw+'"/>');
}
function square(x,y,r=2.75,c=brick,fill=white,sw=1.5){rect(x-r,y-r,r*2,r*2,fill,c,sw)}
function prefix(){
  const data=read('prefix');
  begin(364,'New joint conditions at common injection, token and elapsed-time budgets');
  const starts=[34,199,364], width=136.5, rowH=106, plotH=66;
  const labels=['OTel vs. Generic','OTel vs. Ablation','TrainTicket secondary vs. Ablation'];
  const ticks=[[0,1,2],[0,50,100,150,200],[0,2,4,6],[0,3,6,9,12],[0,50,100,150],[0,5,10,15],[0,3,6,9,12],[0,40,80,120],[0,5,10,15,20,25]];
  for(const [x,s] of [[starts[0],'Injections'],[starts[1],'Tokens (thousands)'],[starts[2],'Elapsed time (min)']])mid(x+width/2,12,s,11.5,ink,true);
  text(12.5,185,'Mean new joint conditions',11.6,ink,'middle',true,-90);
  for(let r=0;r<3;r++){
    const y0=19+r*rowH;
    lineTo(17,y0,509,y0,rule,.72);
    text(18,y0+13.4,'('+String.fromCharCode(97+r)+')  '+labels[r],10.85,ink,'start',true);
    for(let j=0;j<3;j++){
      const i=r*3+j,a=data[i];
      const top=y0+20.5,bot=top+plotH,x0=starts[j],x1=x0+width;
      const mx=a.full.at(-1)[0];
      const xp=x=>x0+width*(x/mx), yp=y=>bot-plotH*(y/12);
      for(const v of [0,4,8,12]){
        lineTo(x0,yp(v),x1,yp(v),v?grid:rule,v?.6:.85);
        right(x0-5,yp(v)+3.15,v,9.55,muted);
      }
      for(const v of ticks[i]){
        const x=xp(v); lineTo(x,bot,x,bot+2.8,rule,.75);
        mid(x,bot+13.5,v,9.45,muted);
      }
      lineTo(x0,top,x0,bot,rule,.8);
      const same=JSON.stringify(a.full)===JSON.stringify(a.control);
      const points=vec=>vec.map(([x,t],i)=>(i?'L':'M')+N(xp(x))+' '+N(yp(t/3))).join(' ');
      path(points(a.full),blue,1.98);
      path(points(a.control),brick,1.78,'none','4.5 2.35');
      const yf=yp(a.full.at(-1)[1]/3),yc=yp(a.control.at(-1)[1]/3);
      if(same){
        square(x1,yc,3.85,brick,white,1.4);dot(x1,yf,1.97,blue);
        mid(x0+width*.5,top+19,'Curves coincide',9.75,muted);
      } else if(Math.abs(yf-yc)<6){
        square(x1,yc,2.45,brick,white,1.4);
        dot(x1,yf,1.88,blue,blue,.45);
      } else {
        square(x1,yc,2.5,brick,white,1.55);dot(x1,yf,2.7,blue,blue,.6);
      }
    }
  }
  lineTo(175,351,199,351,blue,2);dot(187,351,2.7);text(204,354.5,'Full',10.5,blue,'start',true);
  lineTo(245,351,269,351,brick,1.8,'4.5 2.35');square(257,351,2.5);text(274,354.5,'Generic or Ablation',10.15,brick);
  end('prefix');
}
function frontier(){
  const rows=read('frontier').sort((a,b)=>a.coverage-b.coverage||a.pair-b.pair);
  begin(176,'Token use and elapsed time by pair on the TrainTicket frontier');
  const tokenX=n=>66+n*.315, delta=t=>446+t*.77;
  mid(28,11,'History',10.8,ink,true);mid(161,11,'Tokens (thousands)',11.2,ink,true);
  mid(308,11,'Time (s)',11.2,ink,true);mid(431,11,'Full − Ablation (s)',11.2,ink,true);
  mid(17.5,25,'Initial',9.4,muted);mid(45,25,'Pair',9.4,muted);
  lineTo(91,21.5,104,21.5,blue,1.35);dot(98,21.5,2.75);text(109,25,'Full',9.7,blue,'start',true);
  lineTo(157,21.5,170,21.5,brick,1.35);square(164,21.5,2.5);text(175,25,'Ablation',9.7,brick,'start',true);
  right(302,25,'Full',9.7,blue,true);right(349,25,'Ablation',9.7,brick,true);
  mid(401,25,'Faster',9.6,muted);mid(477,25,'Slower',9.6,muted);
  lineTo(0,30,510,30,rule);
  for(const v of [0,100,200,300,400,500]){
    const x=tokenX(v);
    lineTo(x,148,x,154,rule,.64);
    mid(x,167,v,9.4,muted);
  }
  for(const v of [-100,-50,0,50]){
    const x=delta(v);
    lineTo(x,31,x,154,v?grid:muted,v?.68:1);
    mid(x,167,v===0?'0':(v>0?'+':'−')+Math.abs(v),9.35,muted);
  }
  for(const [i,r] of rows.entries()){
    const y=40.8+i*20.35, x=tokenX(r.full_tokens/1000),xx=tokenX(r.ablation_tokens/1000);
    if(i%2===0&&i>0)lineTo(0,y-10,510,y-10,grid,.8);
    if(i%2===0)mid(17.5,y+13.6,r.coverage+'/16',10.15,ink,true);
    mid(45,y+3.4,r.pair,10.05);
    lineTo(x,y,xx,y,line,1.12);dot(x,y,2.95);square(xx,y,2.75);
    right(x-5.5,y+3.35,(r.full_tokens/1000).toFixed(1),9.6,blue);
    text(xx+6,y+3.35,(r.ablation_tokens/1000).toFixed(1),9.6,brick);
    right(302,y+3.4,r.full_s.toFixed(1),10,ink);right(349,y+3.4,r.ablation_s.toFixed(1),10,ink);
    const d=r.full_s-r.ablation_s,dx=delta(d);
    rect(Math.min(dx,delta(0)),y-5.75,Math.abs(dx-delta(0)),11.5,d>0?'#B66242':blue);
    if(d<0)text(dx+5,y+3.2,'−'+(-d).toFixed(1),9.65,white,'start',true);
    else text(dx+4,y+3.35,'+'+d.toFixed(1),9.75,brick,'start',true);
  }
  lineTo(tokenX(0),154,tokenX(500),154,rule);
  lineTo(delta(-100),154,delta(50),154,rule);
  end('frontier');
}
prefix();frontier();
