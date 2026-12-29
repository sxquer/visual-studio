#include <metal_stdlib>
using namespace metal;
constant float TAU=6.283185307f;
enum Mat {TABLE,ARCHIVE,OFFER,EDGE};
struct Vertex {float3 p,n,raw;float4 data;};
struct Frame {float3 eye,right,up,front,light,lright,lup;float4 proj,phase,dims,lightdim,lens;};
struct Hit {float4 pos [[position]];float3 p,n,raw;float4 data;float depth;};
float4 lp(float3 p,constant Frame &f){
 return float4(dot(p,f.lright)/36,dot(p,f.lup)/19,(60-dot(p,f.light))/120,1);
}
vertex float4 vlight(const device Vertex *v [[buffer(0)]],constant Frame&f [[buffer(1)]],uint i [[vertex_id]]){return lp(v[i].p,f);}
vertex Hit vmain(const device Vertex *vtx [[buffer(0)]],constant Frame&f [[buffer(1)]],uint i [[vertex_id]]){
 Vertex v=vtx[i];float3 p=v.p-f.eye;float z=dot(p,f.front);float4 r=float4(dot(p,f.right)*f.proj.x*f.proj.y,dot(p,f.up)*f.proj.x,z*1.001-.4,z);
 return {r,v.p,v.n,v.raw,v.data,z};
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
float shadeAt(float3 p,float3 n,constant Frame &f,depth2d<float> shadow){
 constexpr sampler lin(coord::normalized,filter::linear,address::clamp_to_edge,compare_func::less_equal);
 constexpr sampler near(coord::normalized,filter::nearest,address::clamp_to_edge);
 float3 v=lp(p+.018*n,f).xyz;
 float2 uv=v.xy*float2(.5,-.5)+.5;
 if(any(uv<0)||any(uv>1))return 1;
 // Estimate the blocker distance on the lit side of the penumbra, too.
 float d=0,wt=0;
 for(int t=0;t<12;t++){
  float a=t*2.39996;
  float2 o=float2(cos(a),sin(a))*sqrt(float(t)/12.)*.58;
  float depth=v.z-(.018+dot(f.lright*o.x+f.lup*o.y,n)/max(dot(n,f.light),.18))/120.;
  float q=max(0.,120*(depth-shadow.sample(near,uv+o/float2(72.,-38.))));
  float blend=smoothstep(.038,.14,q);
  d+=q*blend;wt+=blend;
 }
 d/=max(.81,wt);
 float pen=.039+.095*d;
 float sum=0.;
 for(int i=0;i<34;i++){
  float a=i*2.39996;
  float2 o=float2(cos(a),sin(a))*sqrt((float(i)+.5)/34.)*pen;
  float depth=v.z-(.018+dot(f.lright*o.x+f.lup*o.y,n)/max(dot(n,f.light),.18))/120.;
  sum+=shadow.sample_compare(lin,uv+o/float2(72.,-38.),depth);
 }
 return sum/34.;
}
float2 bound(float2 p,float4 b){float2 r=p-b.xy;return float2(dot(r,b.zw),dot(r,float2(-b.w,b.z)));}
float occlude(float2 d,float w){
 float x=length(max(d,0.))+min(max(d.x,d.y),0.);
 return .16+.84*smoothstep(-1.05*w,2.*w,x);
}
fragment half4 lighting(Hit s [[stage_in]],constant Frame&f [[buffer(0)]],depth2d<float> shadow [[texture(0)]],texture2d<float> doc [[texture(1)]]){
 constexpr sampler lin(coord::normalized,filter::linear,address::clamp_to_edge);
 float3 n=normalize(s.n),p=s.p,v=normalize(f.eye-p),l=f.light;
 if(dot(n,v)<0)n=-n;
 int m=int(s.data.x+.1);
 float3 base=0;
 float2 pp=p.xz;
 float2 t=float2(p.x-p.z*.14,p.z+.14*p.x+p.y*.76);
 float2 offset=bound(pp,f.lightdim);
 float2 archive=bound(pp,f.phase);
 float ao=1,rough=.61;
 float warp=noise(t*float2(.3,.98));
 float varnish=0;
 if(m==TABLE){
  float2 u=t;
  u.y+=.37*(fb(t*float2(.142,.29))-.5)+.031*warp+.165*sin(.36*t.x+.5);
  float radius=sqrt(sq(u.y+1.8)+sq(2.4+.14*u.x+.24*warp));
  float bands=fb(float2(u.x*.14,radius*2.64));
  float wave=sin(27.*radius+12.*bands);
  float lines=fb(u*float2(.77,13.5));
  float pores=noise(u*float2(3.44,62.));
  float cr=fb(t*float2(.15,.48));
  float lac=.23*wave+.62*lines+.46*pores+1.2*bands+.7*cr;
  base=mix(float3(.023,.009,.003),float3(.225,.089,.033),pow(saturate(lac*.49-.18),2.1));
  base*=.8+.36*noise(u*float2(8,78));
  n=normalize(n+float3(.02*(pores-.5),0,.095*(pores+lines-1.)));
  varnish=.008+.007*lines+.015*pores;
  rough=.32+.27*cr;
  ao*=occlude(abs(archive)-float2(11.8,10.62),.21);
 }else if(m==ARCHIVE||m==OFFER){
  float2 u=s.raw.xy*(m==ARCHIVE?float2(23.6,21.24):float2(20.9,46.5));
  float tooth=noise(u*32),lint=noise(u*float2(103,29)),flock=fb(u*4.4),wash=fb(u*1.12);
  if(m==ARCHIVE){
   base=doc.sample(lin,s.raw.xy).rgb;
   base=base+base*(1-smoothstep(.002,.055,max(base.r,max(base.g,base.b))))*5.;
  }
  else base=float3(.859,.77,.601);
  base*=1.+.22*(tooth-.5)+.17*(lint-.5)+.143*(flock-.5)+.099*(wash-.5);
  n=normalize(n+float3(.071*(tooth-.5),0,.065*(lint-.5)));
 }else{
  base=s.data.y>.5?float3(.93,.74,.48):float3(.31,.21,.1);
 }
 if(m==ARCHIVE||m==TABLE){
   float gap=.51+1.4*smoothstep(16.,23.25,offset.y);
   ao*=occlude(abs(offset)-float2(10.45,23.25),gap);
 }
 float3 beam=p-f.light*p.y/f.light.y;
 float window=beam.x-.68*beam.z+1.4;
 float mask=smoothstep(-18.,-10.5,window)*(1.-smoothstep(6.4,10.4,window));
 mask*=.13+.87*smoothstep(-17.,-7.0,beam.z+.16*beam.x);
 mask+=.25*smoothstep(11.,14.,window)*(1-smoothstep(14.,17.1,window));
 float sh=shadeAt(p,n,f,shadow);
 float lum=mask*sh;
 float3 warm=float3(1.,.826,.672),cool=float3(.613,.811,1.04);
 float3 env=.096*cool*(.4+.6*n.y)+.046*warm;
 float3 c=base*(env*ao+2.02*lum*warm*saturate(dot(l,n)));
 // Light reflected up from the table just below the lifted tip.
 if(m==TABLE||m==ARCHIVE){
   float bounce=exp(-sq((offset.y-22.7)/3.22)-sq((offset.x+9.)/4.));
   c+=float3(.053,.023,.007)*bounce*(.35+.65*ao);
 }
 if(m==TABLE){
  float spec=pow(saturate(dot(reflect(-v,n),normalize(float3(-.25,.58,-.88)))),13.);
  c+=varnish*((1.8*spec+.43)*lum*warm+.26*ao*cool);
  c*=.39+.61*max(n.y,0.);
  c+=float3(.017,.010,.003)*pow(saturate(dot(n,normalize(float3(.04,.85,.45)))),74.)*lum;
  c+=float3(.028,.022,.018)*pow(saturate(dot(reflect(-v,n),normalize(float3(.23,.53,-.91)))),74.)*ao;

 }else if(m==EDGE)c+=warm*mix(.04,.47,mask)*(.08+.92*s.data.y);
 else if(m==OFFER){
   c+=.017*warm;
   float edge=1.-smoothstep(.001,.009,1.-s.raw.y);
   c+=warm*(.47*edge)*mask;
   float rim=1.-smoothstep(.000,.049,s.raw.x);
   c+=float3(.095,.062,.037)*rim;
  }

 c*=1.-.46*smoothstep(6.,23.,length(float2(p.x*.82,p.z)));
 return half4(half3(c),half(s.depth));
}
float3 tonemap(float3 col){
 float3 lift=float3(.0027,.0036,.0048);
 col=max(0.,col*1.04);
 float3 t=(col*(2.51*col+.03))/(col*(2.43*col+.59)+.14);
 return pow(saturate(t+lift),float3(.471));
}
kernel void grade(constant Frame&f [[buffer(0)]],device uchar4*out [[buffer(1)]],texture2d<half,access::sample> tex [[texture(0)]],uint2 xy [[thread_position_in_grid]]){
 constexpr sampler linear(coord::normalized,filter::linear,address::clamp_to_edge);
 float2 size=f.dims.xy,uv=(float2(xy)+.5)/size;
 float4 s=float4(tex.sample(linear,uv));
 float coc=clamp(abs(f.proj.z-s.a)/max(.2,s.a)*f.proj.w,.64,20.)*size.y/1080;
 float3 c=s.rgb;float sum=1;
 float rad=h2(float2(xy)*.037+f.lens.x*.167);
 int count=coc>3?36:12;
 float occ=0;
 for(int i=0;i<count;i++){
  float a=i*2.399963+rad*TAU;
  float2 o=float2(cos(a),sin(a))*sqrt((i+.47)/count);
  float4 q=float4(tex.sample(linear,uv+o*coc/size));
  float w=1.-smoothstep(.19,2.,abs(s.a-q.a));
  w*=.2+.8*smoothstep(-.035,.01,abs(q.a-f.proj.z)-abs(s.a-f.proj.z)+.01);
  c+=w*q.rgb;sum+=w;
  if(i<12){
   float4 r=float4(tex.sample(linear,uv+float2(cos(a),sin(a))*(.0007+.012*i/12.)*float2(f.proj.y,1)));
   occ+=smoothstep(.003,.052,s.a-r.a)*(1-smoothstep(.055,.29,s.a-r.a));
  }
 }
 c/=sum;c*=1-.09*occ/12;
 float2 p=uv-.5;
 float3 glow=0;
 for(int i=0;i<12;i++){
  float a=i*2.39996+.3;
  float2 o=float2(cos(a),sin(a))*(i+1)*.002;
  float3 q=float3(tex.sample(linear,uv+o*float2(f.proj.y,1)).rgb);
  glow+=max(0.,min(q,4.)-.43);
 }
 c+=glow*.0018;
 c*=1.08-1.07*dot(p,p);
 float fog=.0015+.012*pow(smoothstep(-.33,.72,.6*p.x-.88*p.y),1.8);
 c+=float3(.92,.806,.657)*fog;
 float3 col=tonemap(c);
 float grit=h2(float2(xy)+round(f.lens.z*24)*float2(11.1,5.7))-.5;
 col+=.017*grit;
 uint index=xy.y*uint(size.x)+xy.x;
 if(f.lens.x>0.)col=mix(float3(out[index].rgb)/255.,col,1./(1.+f.lens.x));
 out[index]=uchar4(uchar3(saturate(col)*255+.5),255);
}
