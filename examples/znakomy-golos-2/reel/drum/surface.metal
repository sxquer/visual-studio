#include <metal_stdlib>
using namespace metal;
constant float TAU=6.283185307f;
enum Mat {BLACK,BRASS,EBONY,WOOD,WOOD2,PAPER,END,GOLD,SKIN,BONE,STEEL,MARK,FLOOR,OXIDE,GRIP,SCREW,SEAM};
struct Vertex {float3 p,n,raw;float4 data;};
struct Frame {float3 eye,right,up,front,light,lright,lup;float4 proj,phase,dims,lightdim;};
struct Hit {float4 pos [[position]];float3 p,n,raw;float4 data;float depth;};
float4 lp(float3 p,constant Frame &f){
 return float4(dot(p,f.lright)/6,dot(p,f.lup)/5,(10-dot(p,f.light))/20,1);
}
vertex float4 vlight(const device Vertex *v [[buffer(0)]],constant Frame&f [[buffer(1)]],uint i [[vertex_id]]){return lp(v[i].p,f);}
vertex Hit vmain(const device Vertex *vtx [[buffer(0)]],constant Frame&f [[buffer(1)]],uint i [[vertex_id]]){
 Vertex v=vtx[i];float3 p=v.p-f.eye;float z=dot(p,f.front);float4 r=float4(dot(p,f.right)*f.proj.x*f.proj.y,dot(p,f.up)*f.proj.x,z*1.001-.065,z);
 r.xy+=f.lightdim.zw*r.w;return {r,v.p,v.n,v.raw,v.data,z};
}
float h2(float2 p){
 float3 v=fract(p.xyx*float3(.1031,.1030,.0973));v+=dot(v,v.yzx+19.19);return fract((v.x+v.y)*v.z);
}
float noise(float2 p){
 float2 a=floor(p),q=fract(p);q=q*q*(3-2*q);
 return mix(mix(h2(a),h2(a+float2(1,0)),q.x),mix(h2(a+float2(0,1)),h2(a+1),q.x),q.y);
}
float fb(float2 p){return .51*noise(p)+.27*noise(p*2.23)+.15*noise(p*4.62)+.07*noise(p*12.44);}
float sq(float x){return x*x;}
float shiny(float3 v,float3 n,float3 l,float rough){
 float a=max(.003,rough*rough),b=saturate(dot(normalize(v+l),n));
 return a*a/max(.00001,sq(1+(a*a-1)*b*b))*saturate(dot(l,n))*.105;
}
float3 reflectStudio(float3 r,float rough){
 float w=.04+rough*.6;
 float sky=smoothstep(-.55,.77,r.y);
 float3 col=mix(float3(.026,.017,.011),float3(.46,.41,.33),sky);
 float k=pow(saturate(dot(r,normalize(float3(.3,1,.39)))),18.0);
 float rim=pow(saturate(dot(r,normalize(float3(-.92,.62,-.85)))),9.0);
 col+=float3(2.7,1.7,.85)*k+float3(.94,1,1.12)*rim;
 float line=abs(dot(r,normalize(float3(1,-.175,.1)))+.267);
 col+=float3(2.5,2.22,1.68)*(1-smoothstep(.017,.023+w*.52,line))*smoothstep(-.8,.6,r.y);
 col+=float3(3.6,2.42,1.36)*(1-smoothstep(.03,.035+.25*w,abs(r.y-.55)))*smoothstep(-.38,.11,r.z);
 col*=.28+.72*smoothstep(-.12-w,.1+w,abs(r.y+.06)-.13);
 return col;
}
float wave(float u,float mid,float loss){
 float a=TAU*(u-mid);
 return .045f*smoothstep(0.,.092,u-mid)*(1-smoothstep(loss-.08,loss,u))*(.75+.25*sin(a*3.73))*(.76*sin(a*15.4+.68*sin(a*2.3))+.18*sin(a*30.8+.7)+.06*sin(a*47.3));
}
float shadowAt(float3 p,float3 n,constant Frame&f,depth2d<float> shadow){
 constexpr sampler smp(coord::normalized,filter::linear,address::clamp_to_edge,compare_func::less_equal);
 float3 l=lp(p+.002*n,f).xyz;
 float2 uv=l.xy*float2(.5,-.5)+.5;
 if(any(uv<0)||any(uv>1))return 1;
 float vis=0;
 for(int t=0;t<12;t++){
  float a=t*2.4; float2 xy=float2(cos(a),sin(a))*sqrt(float(t))*.00026;
  vis+=shadow.sample_compare(smp,uv+xy,l.z-.00016);
 }
 return vis/12;
}
fragment half4 lighting(Hit s [[stage_in]], constant Frame&f [[buffer(0)]],depth2d<float> shadow [[texture(0)]]){
 float3 n=normalize(s.n),p=s.p,v=normalize(f.eye-p),l=f.light;
 if(dot(n,v)<0)n=-n;
 int m=int(s.data.x+.1);
 float3 base=float3(.28,.118,.037),spec=float3(.53,.34,.155),em=0;
 float rough=.31,metal=.86,ao=1,env=.8;
 float2 matuv=float2(p.x+.37*p.y,p.z+.63*p.y);
 float grain=fb(matuv*9),dust=noise(matuv*250);
 float angle=atan2(s.raw.z,s.raw.y);
 if(m==PAPER){
  float x=s.raw.x;
  float u0=f.phase.x;
  float theta=atan2(p.z,p.y)/TAU;
  float distance=fract(theta);
  float u=u0-distance;
  float center=round(-p.x/.30-distance);
  u-=center;
  float dx=p.x+.3*(u0-u)-wave(u,f.phase.y,f.phase.z);
  float2 so=float2(x,angle);
  float grit=noise(so*470);
  float soot=fb(so*float2(43,2))*.29+fb(so*17)*.48+grit*.23;
  base=float3(.014,.017,.020)*(.41+soot*1.24);spec=float3(.014,.014,.016);rough=.81;metal=0;env=.115;
  float seam=abs(angle+1.91);
  base*=1-.4*(1-smoothstep(.001,.005,seam));
  base+=float3(.057,.041,.025)*(1-smoothstep(.001,.002,abs(seam-.007)));
  float fade=clamp(s.depth/f.dims.y*.54,.00025,.0048);
  float vel=(wave(u+.001,f.phase.y,f.phase.z)-wave(u-.001,f.phase.y,f.phase.z))/.002;
  float lineWidth=.0048*sqrt(1+sq((.3+vel)/TAU));
  float stroke=1-smoothstep(lineWidth-fade,lineWidth+fade,abs(dx+(grit-.5)*.0018));
  stroke*=step(0.,u)*step(u,min(f.phase.z,u0)+1e-6);
  float3 rawpaper=float3(.81,.73,.52)*(.76+.37*grit);
  base=mix(base,rawpaper,stroke);em+=float3(.438,.368,.251)*stroke;
  ao*=.66+.34*smoothstep(0.,.048,1.76-abs(x));
  ao*=1-.74*exp(-length(float2(p.x-f.phase.w,p.z))/.042)*(1.-smoothstep(f.phase.z,f.phase.z+.03,f.phase.x));
 }else if(m==WOOD||m==WOOD2||m==FLOOR){
  float2 t=m==WOOD && p.y>.1?float2(p.x,angle*1.16):float2(p.x,p.z+p.y*.8);
  t.y+=.054*fb(t*float2(2.2,1.4))+.019*sin(t.x*1.37);
  float heart=fb(t*float2(.83,9.73)),vein=fb(t*float2(3,109)),coarse=fb(t*float2(.4,1.41));
  float g=.28+.52*heart+.3*vein+.23*coarse;
  float rings=sin(160*t.y+coarse*28+vein*2);
  base=mix(float3(.013,.004,.0025),float3(.31,.083,.023),pow(saturate(g-.13+.036*rings),2.25));
  if(m==FLOOR)base*=.08;
  if(m==WOOD2)base*=.44;
  if(m==WOOD&&p.y>.1){
   float joint=abs(fract(angle*16/TAU)-.5);
   base*=.94+.06*sin(angle*16);
   base*=.72+.28*smoothstep(.001,.005,joint);
  }
  spec=float3(.056,.039,.028);rough=.47+.11*(heart-.5);metal=.04;env=.39;
 }else if(m==SKIN){
  float2 xy=s.raw.yz;
  float r=length(xy);
  float w=fb(xy*17)+.5*fb(xy*3)+.22*noise(xy*355);
  float fold=fb(float2(angle*35,r*17));
  w+=(fold-.5)*smoothstep(.144,.48,r)*.66;
  ao*=.25+.75*smoothstep(.01,.082,.47-r)*smoothstep(.07,.18,r);
  base=mix(float3(.31,.166,.074),float3(.815,.634,.391),w-.18);
  em+=float3(.118,.082,.043)*ao;
  spec=float3(.041);metal=.015;rough=.62;env=.23;
 }else if(m==BONE){
  base=mix(float3(.89,.628,.313),float3(.44,.22,.07),s.raw.x*.57);
  base*=.83+.17*sin(12*s.raw.y+.2*s.raw.x);
  spec=float3(.23,.16,.098);rough=.39;metal=.08;env=.45;
  em+=float3(.064,.044,.016);
 }else if(m==MARK){
  base=float3(.98,.7,.25);spec=float3(.09);metal=.04;rough=.65;em+=float3(.32,.2,.11);
 }else{
  if(m==END){spec=float3(.54,.299,.112);base=float3(.27,.113,.031);rough=.40;
   float r=length(s.raw.yz);rough+=.04*sin(672*r);ao*=.7+.3*smoothstep(.16,.67,r);}
  if(m==STEEL || m==SCREW){spec=float3(.355,.336,.284);base=float3(.09,.076,.059);rough=.29;}
  if(m==SCREW&&abs(s.raw.z)<.003&&abs(s.raw.y)<.016){spec*=.055;base*=.08;}
  if(m==GOLD){spec=float3(.783,.549,.275);base=float3(.515,.28,.076);rough=.235;}
  if(m==EBONY||m==OXIDE){spec*=m==OXIDE?.36:.085;base*=m==OXIDE?.31:.06;rough=.42;}
  float age=.68+.32*smoothstep(.18,.57,grain)+.069*(dust-.5);
  spec*=age;base*=age;rough+=.14*(grain-.5)+.12*(dust-.5);
  float scratch=noise(matuv*float2(320,9));
  rough+=.068*(scratch-.5);n=normalize(n+.014*(float3(scratch,dust,grain)-.5));
 }
 float sh=shadowAt(p,n,f,shadow);
 float3 warm=float3(1,.788,.565),cool=float3(.56,.728,.87);
 float3 back=normalize(float3(-.31,.61,-.76));
 float3 side=normalize(float3(-.33,.04,1));
 float nl=saturate(dot(n,l)),nb=saturate(dot(n,back)),ns=saturate(dot(n,side)),nv=saturate(dot(n,v));
 float fres=pow(1-nv,4.);
 float3 diff=base*(.102+.061*n.y+nl*warm*1.22*sh+nb*cool*.71+ns*.148);
 float3 refl=reflectStudio(reflect(-v,n),rough);
 float3 sp=mix(spec,float3(.75),.55*fres);
 float3 hl=sh*shiny(v,n,l,rough)*warm*.71+shiny(v,n,back,rough+.05)*cool*.95;
 float3 color=diff*(1-metal*.50)+sp*(refl*env*(.36+.64*sh)+hl)+em;
 if(m==FLOOR){color*=.10+.65*exp(-length(p.xz)*.33);color+=float3(.011,.012,.014);}
 float keypool=1-.71*smoothstep(.17,4.8,length(float3(.84,1,1)*(p-float3(-.36,1.5,-.2))));
 color*=keypool*ao;
 if(m==FLOOR)color+=float3(.013,.013,.013);
 return half4(half3(min(color,14.)),half(s.depth));
}
float3 tonemap(float3 col){
 float3 lift=float3(.0027,.0036,.0048);
 col=max(0.,col*1.21);
 float3 t=(col*(2.51*col+.03))/(col*(2.43*col+.59)+.14);
 return pow(saturate(t+lift),float3(.471));
}
kernel void grade(constant Frame&f [[buffer(0)]],device uchar4*out [[buffer(1)]],texture2d<half,access::sample> tex [[texture(0)]],uint2 xy [[thread_position_in_grid]]){
 constexpr sampler linear(coord::normalized,filter::linear,address::clamp_to_edge);
 float2 size=f.dims.xy,uv=(float2(xy)+.5)/size;
 float4 s=float4(tex.sample(linear,uv));
 float coc=clamp(abs(f.proj.z-s.a)/max(.2,s.a)*f.proj.w,.64,20.)*size.y/1080;
 float3 c=s.rgb;float sum=1;
 float rad=h2(float2(xy)*.037+f.lightdim.x*.216);
 int count=coc>3?36:12;
 float occ=0;
 for(int i=0;i<count;i++){
  float a=i*2.399963+rad*TAU;
  float2 o=float2(cos(a),sin(a))*sqrt((i+.47)/count);
  float4 q=float4(tex.sample(linear,uv+o*coc/size));
  float w=1.-smoothstep(.12,.42,abs(s.a-q.a));
  w*=.2+.8*smoothstep(-.035,.01,abs(q.a-f.proj.z)-abs(s.a-f.proj.z)+.01);
  c+=w*q.rgb;sum+=w;
  if(i<12){
   float4 r=float4(tex.sample(linear,uv+float2(cos(a),sin(a))*(.0007+.012*i/12.)*float2(f.proj.y,1)));
   occ+=smoothstep(.003,.052,s.a-r.a)*(1-smoothstep(.055,.29,s.a-r.a));
  }
 }
 c/=sum;c*=1-.74*occ/12;
 float2 p=uv-.5;
 float3 glow=0;
 for(int i=0;i<12;i++){
  float a=i*2.39996+.3;
  float2 o=float2(cos(a),sin(a))*(i+1)*.002;
  float3 q=float3(tex.sample(linear,uv+o*float2(f.proj.y,1)).rgb);
  glow+=max(0.,min(q,4.)-.43);
 }
 c+=glow*.0018;
 c*=1.05-.84*dot(p,p);
 float3 dir=normalize(f.front+(p.x*f.right/f.proj.y-p.y*f.up)/f.proj.x);
 float2 viewport=dir.xy*.67+dir.z*.33;
 float fog=fb(viewport*3.8)*.57+fb(viewport*12)*.27+fb(viewport*1.5)*.16;
 float shaft=pow(saturate(dot(dir,normalize(float3(-.36,.26,-.94)))),5.);
 float3 backdrop=float3(.002,.003,.006)+shaft*float3(.014,.016,.016)*(.37+fog);
 float fogAmount=smoothstep(8.,31.,s.a);
 c=mix(c,backdrop,fogAmount);
 c+=float3(.048,.033,.016)*smoothstep(0.,.87,(.54-p.y)*(.61-p.x))*fog*(.22+.78*fogAmount);
 c*=1.-.54*dot(p,p);
 float3 col=tonemap(c);
 float grit=h2(float2(xy)+round(f.dims.z*24)*float2(11.1,5.7))-.5;
 col+=.014*grit;
 uint index=xy.y*uint(size.x)+xy.x;
 if(f.lightdim.x>0.)col=mix(float3(out[index].rgb)/255.,col,1./(1.+f.lightdim.x));
 out[index]=uchar4(uchar3(saturate(col)*255+.5),255);
}
