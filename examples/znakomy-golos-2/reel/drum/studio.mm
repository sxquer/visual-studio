#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <simd/simd.h>
#include <vector>
#include <cmath>
#include <cstdio>
#include <cassert>
#include <algorithm>
#include <chrono>
using V=simd_float3;
using F=simd_float4;
using namespace std;
const V X={1,0,0},Y={0,1,0},Z={0,0,1},O={0,0,0};
const float tau=2*M_PI;
enum Mat {BLACK,BRASS,EBONY,WOOD,WOOD2,PAPER,END,GOLD,SKIN,BONE,STEEL,MARK,FLOOR,OXIDE,GRIP,SCREW,SEAM};
struct Vertex{V p,n,raw;F data;};
struct Frame {V eye,right,up,front,light,lright,lup; F proj,phase,dims,lightdim;};
vector<Vertex> vert;
vector<unsigned> idx;
V unit(V v){return simd_normalize(v);}
V crossp(V v,V w){return simd_cross(v,w);}
float sat(float a){return clamp(a,0.f,1.f);}
float smooth(float a,float b,float x){float t=sat((x-a)/(b-a));return t*t*(3-2*t);}
float mix(float x,float y,float t){return x+t*(y-x);}
V mix(V x,V y,float t){return x+t*(y-x);}
float spin=0,shift=0,def=0,lift=0,mid=0,loss=0;
V drum,arm;
struct PR{float d,r;};
void face(unsigned a,unsigned b,unsigned c,unsigned d){idx.insert(idx.end(),{a,b,c,a,c,d});}
void vertex(V p,V n,V raw,Mat mat,float a=0,float b=0,float c=0){vert.push_back({p,n,raw,{float(mat),a,b,c}});}
void lathe(V origin,V axis,vector<PR> profile,Mat mat,int seg=80,float angle=0,bool smoothN=false){
 axis=unit(axis);
 V j=abs(axis.y)<.92 ? unit(Y-axis*axis.y) : unit(Z-axis*axis.z);
 V k=crossp(axis,j);
 vector<V> q(seg+1);
 for(int i=0;i<=seg;i++){float a=tau*i/seg+angle;q[i]=cosf(a)*j+sinf(a)*k;}
 for(int m=1;m<profile.size();m++){
   PR a=profile[m-1],b=profile[m];unsigned start=vert.size();
   for(int s=0;s<2;s++){
    PR p=s?b:a,p0=smoothN?profile[max(0,m+s-2)]:a,p1=smoothN?profile[min(int(profile.size())-1,m+s)]:b;
    for(int i=0;i<=seg;i++){
     float h=tau*i/seg;
     V v=origin+axis*p.d+q[i]*p.r;
     V n=unit(q[i]*(p1.d-p0.d)-axis*(p1.r-p0.r));
     vertex(v,n,V{p.d,cosf(h)*p.r,sinf(h)*p.r},mat,h,p.r);
     if(s&&i)face(start+i-1,start+i,start+i+seg+1,start+i+seg);
    }
   }
 }
}
void bar(V a,V b,float r,Mat mat,int seg=36,float bevel=-1,float twist=0){
 V axis=b-a;float L=simd_length(axis);
 float h=bevel<0?min(L*.18f,r*.10f):bevel;h=min(h,.49f*L);
 if(h<=.000001)lathe(a,axis,{{0,0},{0,r},{L,r},{L,0}},mat,seg,twist);
 else lathe(a,axis,{{0,0},{0,r-h},{h*.27f,r-h*.31f},{h,r},{L-h,r},{L-.27f*h,r-.31f*h},{L,r-h},{L,0}},mat,seg,twist);
}
void ring(V c,V axis,float rad,float wire,Mat mat,int seg=96,int sections=10){
 vector<PR> p; for(int i=0;i<=sections;i++){float a=tau*i/sections;p.push_back({sinf(a)*wire,rad+cosf(a)*wire});}
 lathe(c,axis,p,mat,seg,0,true);
}
void box(V c,V a,V b,V d,Mat m){
 for(int i=0;i<3;i++){
  for(float s:{-1.f,1.f}){
   auto start=vert.size();
   for(auto h:vector<V>{-a-b,a-b,a+b,-a+b})vertex(c+h+d*s,unit(d)*s,h,m);
   face(start,start+1,start+2,start+3);
  }V v=a;a=b;b=d;d=v;
 }
}
void slab(V c,float w,float h,float d,float rad,Mat m){
 // Softly rounded plan, with a bevel around top and bottom.
 vector<V> path;
 for(int s=0;s<4;s++)for(int i=0;i<=12;i++){
  float a=(s+i/12.f)*tau/4;
  path.push_back(V{(s==0||s==3?w:-w)-((s==0||s==3)?rad:-rad)+cosf(a)*rad,0,(s<2?d:-d)-(s<2?rad:-rad)+sinf(a)*rad});
 }
 for(int i=0;i<path.size();i++){
  V a=path[i],b=path[(i+1)%path.size()],n=unit(crossp(Y,b-a));
  int u=vert.size();
  for(auto q:vector<V>{a-h*Y,b-h*Y,b+h*Y,a+h*Y})vertex(c+q,n,q,m);face(u,u+1,u+2,u+3);
  for(float s:{1.f,-1.f}){
   u=vert.size();for(auto q:vector<V>{a,b,O})vertex(c+q+s*h*Y,Y*s,q,m);
   idx.insert(idx.end(),{unsigned(u),unsigned(u+1),unsigned(u+2)});
  }
 }
}
V mp={-.54f,2.22f,-.45f};
size_t hornBegin, hornEnd,penBegin;
void buildStatic(){
 // Ebonised mahogany platform, with a single fine brass fillet.
 V b={-1.f,-1.77f,-.14f};
 slab(b-.23f*Y,4.46,.07,1.95,.22,EBONY);slab(b-.14f*Y,4.5,.035,1.99,.24,WOOD2);
 slab(b-.094f*Y,4.48,.012,1.97,.23,BRASS);slab(b,4.42,.09,1.91,.2,WOOD);
 slab(b+.103f*Y,4.39,.018,1.88,.18,WOOD2);
 for(float a:{-1.f,1.f})for(float z:{-1.f,1.f}){
  V v=b+4.1f*a*X+1.6f*z*Z;
  bar(v-.43f*Y,v-.299f*Y,.21,BRASS);
  bar(v-.44f*Y,v-.39f*Y,.23,EBONY);
 }
 box(V{0,-2.25f,0},80*X,.04f*Y,80*Z,FLOOR);
 // fixed brass standards with bearing housings
 for(float xx:{-2.435f,3.099f}){
  V w=X*xx;
  for(float s:{-1.f,1.f}){
   V foot=w-1.643f*Y+s*.61f*Z;
   bar(foot,foot+.077f*Y,.19,OXIDE);
   bar(foot+.07f*Y,foot+.12f*Y,.15,BRASS);
   V hinge=w-.22f*Y+s*.09f*Z;
   bar(foot+.115f*Y,hinge,.073,BRASS);
   bar(foot+.10f*Y,foot+.30f*Y-s*.08f*Z,.09,OXIDE);
   ring(w-.64f*Y+s*.17f*Z,X,.158,.027,BRASS,44,7);
  }
  bar(w-.32f*Y,w-.08f*Y,.128,BRASS);
  bar(w-.128f*X,w+.128f*X,.228,OXIDE,72);
  for(float s:{-1.f,1.f}){
   bar(w+.119f*s*X,w+.154f*s*X,.192,BRASS,64);
   ring(w+.154f*s*X,X,.153,.011,GOLD,64);
  }
  for(float z:{-1.f,1.f}){
   bar(w+z*.208f*Z-.02f*Y,w+z*.252f*Z-.02f*Y,.052,SCREW,28,.009);
   ring(w-.584f*Y+z*.153f*Z,X,.068,.018,BRASS,40,8);
  }
  bar(w+.2f*Y,w+.345f*Y,.047,STEEL);bar(w+.32f*Y,w+.37f*Y,.095,BRASS,24);
 }
 // turned horn stand
 V stand={-3.04f,-1.64f,-.45f};
 lathe(stand,Y,{{0,0},{0,.62},{.04,.62},{.095,.54},{.11,.51},{.12,.39},{.19,.37},{.29,.22},{.32,.22},{.355,.18},{.42,.18},{.46,.135},{.62,.096},{1.78,.113},{1.87,.15},{1.91,.15},{1.94,.21},{2,.21},{2.15,.33},{2.42,.33}},BRASS,80);
 for(float h:{.128f,.38f,.5f,1.78f,1.87f})ring(stand+Y*h,Y,h<.2f?.355f:h<.45f?.18f:.136f,.02,OXIDE);
 for(int i=0;i<8;i++){float a=tau*i/8;V p=stand+.476f*(X*cosf(a)+Z*sinf(a))+.103f*Y; bar(p,p+.027f*Y,.037,STEEL,14);}
 // Telescoping upper support permits a vertical clearance after the demonstration.
 bar(stand+2.35f*Y,stand+3.1f*Y,.155,OXIDE);
 hornBegin=vert.size();
 lathe(stand,Y,{{2.40f,.194f},{2.44f,.227f},{2.55f,.233f},{2.66f,.31f},{2.76f,.39f}},BRASS,60);
 // Horn flares towards the open left end, axis parallel to spindle.
 vector<PR> profile={{-3.96f,1.436f},{-3.76f,1.398f},{-3.21f,1.313f},{-2.6f,1.231f},{-2.08f,1.156f},{-1.54f,1.05f},{-1.17f,.963f},{-.85f,.859f},{-.60f,.746f},{-.4f,.621f},{-.32f,.57f}};
 lathe(mp,X,profile,WOOD,160,0,true);
 lathe(mp,X,{{-3.96f,0},{-3.96f,1.439f},{-3.9f,1.44f},{-3.89f,1.424f}},OXIDE,160);
 for(auto band:vector<PR>{{-3.927f,1.44f},{-3.76f,1.406f},{-2.08f,1.165f},{-.85f,.868f},{-.40f,.639f}}){
  V p=mp+band.d*X;
  lathe(p,X,{{-.044f,band.r-.02f},{-.044f,band.r+.025f},{-.039f,band.r+.03f},{.04f,band.r+.018f},{.044f,band.r+.014f},{.044f,band.r-.045f}},BRASS,144);
  ring(p-.039f*X,X,band.r+.023,.012,GOLD,144,8);ring(p+.041f*X,X,band.r+.013,.012,BRASS,144,8);
 }
 lathe(mp,X,{{-.375f,.59f},{-.355f,.6f},{-.3f,.59f},{-.26f,.549f},{-.2f,.54f},{-.195f,.58f},{-.155f,.58f},{-.155f,0}},OXIDE,144);
 ring(mp-.275f*X,X,.556,.016,GOLD);
 lathe(mp,X,{{-.164f,.56f},{-.14f,.593f},{-.129f,.598f},{-.034f,.598f},{-.023f,.594f},{-.011f,.586f},{-.011f,.482f},{-.018f,.471f},{-.065f,.468f}},BRASS,192);
 ring(mp-.012f*X,X,.574,.008,GOLD,160);
 ring(mp-.018f*X,X,.47,.013,OXIDE,160);
 ring(mp-.02f*X,X,.465,.005,GOLD,160);
 for(int i=0;i<12;i++){
  float a=(i+.5f)*tau/12;V p=mp+.531f*(Y*cosf(a)+Z*sinf(a));
  bar(p-.014f*X,p+.002f*X,.027,OXIDE,28,.005);
  bar(p-.006f*X,p+.006f*X,.022,SCREW,24,.004,a*4.31);
 }
}
void buildDynamic(){
 for(size_t i=hornBegin;i<hornEnd;i++)vert[i].p.y+=lift;
 float r=spin*tau;
 V d=drum=X*(.85f-.30f*spin);
 lathe(d,X,{{-1.76f,1},{1.76f,1}},PAPER,400,r);
 for(float s:{-1.f,1.f}){
  V end=d+1.76f*s*X;
  bar(end-.014f*s*X,end+.078f*s*X,1.003,END,240,.014,r);
  ring(end-.008f*s*X,X,1,.008,GOLD,216);
  ring(end+.066f*s*X,X,.995,.013,BRASS,216);
  for(float rad:{.935f,.85f,.741f,.332f})ring(end+.078f*s*X,X,rad,.009,rad>.9?GOLD:OXIDE,144,7);
  for(int i=0;i<8;i++){
   float a=r+tau*i/8;
   V p=end+.077f*s*X+.89f*(Y*cosf(a)+Z*sinf(a));
   bar(p,p+.014f*s*X,.026,SCREW,18,.004,r+i*.882);
  }
  bar(end+.076f*s*X,end+.106f*s*X,.29,OXIDE);
  bar(end+.1f*s*X,end+.158f*s*X,.25,BRASS);
  bar(end+.151f*s*X,end+.284f*s*X,.157,OXIDE);
  V v=cosf(r)*Y+sinf(r)*Z,w=crossp(X,v);
  box(end+.032f*s*X+1.004f*v,.041f*X,.004f*v,.047f*w,OXIDE);
  box(end+.032f*s*X+1.009f*v,.038f*X,.002f*v,.023f*w,MARK);
  box(end+.079f*s*X+.90f*v,.003f*X,.097f*v,.023f*w,MARK);
 }
 bar(d-3.53f*X,d+3.59f*X,.093,STEEL,64,.01,r);
 for(int j=0;j<38;j++)ring(d+(-3.485f+j*.038f)*X,X,.093,.007,OXIDE,28,5);
 V h=d+3.56f*X,cr=cosf(r-.92)*Y+sinf(r-.92)*Z;
 bar(h-.125f*X,h+.045f*X,.138,BRASS);
 bar(h,h+.76f*cr,.069,BRASS);bar(h+.76f*cr-.069f*X,h+.76f*cr+.18f*X,.118,OXIDE);
 lathe(h+.76f*cr,X,{{.14f,.054f},{.185f,.12f},{.27f,.115f},{.39f,.105f},{.56f,.127f},{.67f,.145f},{.75f,.104f},{.785f,0}},WOOD2,40,r,true);
 penBegin=vert.size();
 // Diaphragm on brass retainer
 vector<PR> skin;
 for(int i=0;i<=24;i++){float a=i/24.f;skin.push_back({-.037f+def*powf(1-a*a,2),.48f*a});}
 lathe(mp,X,skin,SKIN,120,0,true);
 V c=mp+X*(def-.037f);bar(c-.014f*X,c+.014f*X,.09,BRASS,70);
 ring(c+.013f*X,X,.079,.007,GOLD,64);
 bar(c+.013f*X,c+.08f*X,.053,OXIDE);bar(c+.07f*X,c+.152f*X,.036,BRASS);
 V a=c+.132f*X;
 V tip=X*def+Y;
 V b=a+V{.23f,-.26f,.08f},e=tip+V{-.051f,.51f,-.12f};
 auto pt=[&](float t){return (1-t)*(1-t)*(1-t)*a+3*t*(1-t)*(1-t)*b+3*t*t*(1-t)*e+t*t*t*tip;};
 V lastn=X;
 for(int i=0;i<=56;i++){
  float t=i/56.f,rad=mix(.032f,.0025f,pow(t,1.46f));
  V p=pt(t),n=unit(pt(t+.001)-pt(t-.001));
  V l=unit(lastn-n*simd_dot(lastn,n)),k=crossp(n,l);lastn=l;
  for(int j=0;j<=16;j++){
   float phi=tau*j/16;V v=cosf(phi)*l+sinf(phi)*k;
   unsigned m=vert.size();
   vertex(p+rad*v,v,V{t,phi,rad},BONE);
   if(i&&j)face(m-18,m-17,m,m-1);
  }
 }
 bar(a-.019f*X,a+.04f*X,.054,SCREW,32,.005);
 bar(pt(.016),pt(.126),.043,BRASS);bar(pt(.126),pt(.146),.046,OXIDE);
 for(float t:{.051f,.072f,.103f,.137f})ring(pt(t),pt(t+.01f)-pt(t-.01f),.043,.003,GOLD,48,6);
 for(size_t i=penBegin;i<vert.size();i++)vert[i].p.y+=lift;
}
// Staging times, seconds from first frame.
float duration=20,start=7,voice=11.5f,stop=19.43f;
float membraneAt=-1,quillAt=-1,quillMoving=-1,lineAt=-1;
struct Key{ float sec; V target; float dist,az,el,roll,aperture;};
Key operator+(Key x, Key y){return {x.sec+y.sec,x.target+y.target,x.dist+y.dist,x.az+y.az,x.el+y.el,x.roll+y.roll,x.aperture+y.aperture};}
Key operator*(Key x,float y){return {x.sec*y,x.target*y,x.dist*y,x.az*y,x.el*y,x.roll*y,x.aperture*y};}
Key interp(vector<Key> &k,float t){
 int n=k.size(),i=0;while(i<n-2&&k[i+1].sec<t)i++;
 Key a=k[max(0,i-1)],b=k[i],c=k[i+1],d=k[min(n-1,i+2)];
 float len=c.sec-b.sec,x=sat((t-b.sec)/len),q=x*x*(3-2*x);
 return b*(1-q)+c*q+(c+a*(-1))*(len/(c.sec-a.sec)*x*(1-x)*(1-x))+(d+b*(-1))*(len/(d.sec-b.sec)*x*x*(x-1));
}
float wave(float u){
 float a=tau*(u-mid);
 return .045f*smooth(0,.092f,u-mid)*smooth(loss,loss-.08f,u)*(.75f+.25f*sinf(a*3.73f))*(.76f*sinf(a*15.4f+.68f*sinf(a*2.3f))+.18f*sinf(a*30.8f+.7f)+.06f*sinf(a*47.3f));
}
Frame setup(float t,int w,int h){
 float speed=clamp(1.02f/(voice-start-.31f),.203f,.265f);
 auto turns=[&](float s){
  float x=max(0.f,s-start),v=.62f;
  return speed*(x<v?.5f*x*x/v:x-.5f*v);
 };
 mid=turns(voice);loss=turns(stop);spin=turns(t)-.87f*turns(t-(stop-start)-.10f);
 def=wave(spin);lift=.244f*smooth(stop,stop+.39f,t);
 float a=start,b=voice,c=stop;
 float diaphragm=membraneAt<0?a*.61f:membraneAt;
 float nib=quillAt<0?a*.845f:quillAt;
 float moving=quillMoving<0?b+.465f*(c-b):quillMoving;
 float seeing=lineAt<0?c-1.16f:lineAt;
 vector<Key> track={
 {0,{-.485f,.50f,-.27f},12.55f,32,12,-2,29},
 {diaphragm*.57f,{-.6f,1.91f,-.35f},5.35f,51,8,-3,53},
 {diaphragm,{-.46f,2.124f,-.393f},3.03f,59,4,-4,69},
 {nib,{-.23f,1.63f,-.20f},3.42f,50,11,-3,39},
 {a+min(.71f,.4f*(b-a)),{-.07f,.644f,.24f},4.79f,19,19,0,37},
 {mix(a,b,.71f),{-.24f,.681f,.406f},4.83f,-17,24,3,31},
 {b+min(1.22f,.7f*(moving-b)),{-.32f,1.737f,-.18f},3.66f,34,18,2,29},
 {moving,{-.16f,1.307f,.11f},3.02f,42,18,4,28},
 {seeing,{-.297f,.96f,.32f},1.79f,51,35,6,31},
 {duration,{-.31f,.958f,.32f},1.84f,55,36,8,34}};
 auto k=interp(track,t);
 float az=k.az*tau/360,el=k.el*tau/360,ro=k.roll*tau/360;
 Frame f;f.front=-V{sinf(az)*cosf(el),sinf(el),cosf(az)*cosf(el)};
 f.eye=k.target-k.dist*f.front;
 f.right=unit(crossp(f.front,Y));f.up=unit(crossp(f.right,f.front));
 V rt=f.right;f.right=cosf(ro)*rt+sinf(ro)*f.up;f.up=cosf(ro)*f.up-sinf(ro)*rt;
 f.light=unit(V{.76f,1,.21f});f.lright=unit(crossp(-f.light,Y));f.lup=unit(crossp(f.lright,-f.light));
 f.proj={1/.327f,h/(float)w,k.dist,k.aperture};
 f.phase={spin,mid,loss,def};f.dims={float(w),float(h),t,drum.x}; f.lightdim={13,11,.1f,60.f};
 return f;
}
id<MTLDevice> gpu;
id<MTLCommandQueue> queue;
id<MTLLibrary> lib;
id<MTLRenderPipelineState> shade,depth;
id<MTLComputePipelineState> finish;
id<MTLTexture> lightbuffer,zbuffer,beauty;
id<MTLDepthStencilState> depthstate;
id<MTLBuffer> vb,ib,output;
id<MTLTexture> tex(int w,int h,MTLPixelFormat fmt){
 auto d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];d.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;d.storageMode=MTLStorageModePrivate;return [gpu newTextureWithDescriptor:d];
}
void check(NSError*e){if(e){NSLog(@"%@",e);exit(2);}}
id<MTLRenderPipelineState> pipe(bool shadow){
 MTLRenderPipelineDescriptor* p=[MTLRenderPipelineDescriptor new];p.vertexFunction=[lib newFunctionWithName:shadow?@"vlight":@"vmain"];
 if(!shadow){p.fragmentFunction=[lib newFunctionWithName:@"lighting"];p.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA16Float;}
 p.depthAttachmentPixelFormat=MTLPixelFormatDepth32Float;
 NSError* err=nil;auto pl=[gpu newRenderPipelineStateWithDescriptor:p error:&err];check(err);return pl;
}
void initgpu(int w,int h,int sw,int sh){
 gpu=MTLCreateSystemDefaultDevice();assert(gpu);
 queue=[gpu newCommandQueue];NSError *err=nil;
 NSString*source=[NSString stringWithContentsOfFile:@"surface.metal" encoding:NSUTF8StringEncoding error:&err];check(err);
 lib=[gpu newLibraryWithSource:source options:nil error:&err];check(err);
 shade=pipe(false);depth=pipe(true);
 finish=[gpu newComputePipelineStateWithFunction:[lib newFunctionWithName:@"grade"] error:&err];check(err);
 lightbuffer=tex(3072,3072,MTLPixelFormatDepth32Float);
 zbuffer=tex(sw,sh,MTLPixelFormatDepth32Float);
 beauty=tex(sw,sh,MTLPixelFormatRGBA16Float);
 auto ds=[MTLDepthStencilDescriptor new];ds.depthCompareFunction=MTLCompareFunctionLess;ds.depthWriteEnabled=YES;
 depthstate=[gpu newDepthStencilStateWithDescriptor:ds];
 vb=[gpu newBufferWithLength:32<<20 options:MTLResourceStorageModeShared];ib=[gpu newBufferWithLength:16<<20 options:MTLResourceStorageModeShared];
 output=[gpu newBufferWithLength:w*h*4 options:MTLResourceStorageModeShared];
}
int baseN,baseI,samples=1;
void render(int w,int h,float sec){
 for(int pass=0;pass<samples;pass++){
 float shutter=.242f;float t=sec+((pass+.5f)/samples-.5f)*shutter/24;
 auto f=setup(t,w,h);
 float jitter=(samples==1)?0.f:.66f,phi=tau*(pass+.16f)/samples;
 f.lightdim=F{float(pass),float(samples),jitter*cosf(phi)/w,jitter*sinf(phi)/h};
 vert.resize(baseN);idx.resize(baseI);buildDynamic();
 if(vert.size()*sizeof(Vertex)>vb.length || idx.size()*4>ib.length){fprintf(stderr,"increase buffer %lu %lu\n",vert.size(),idx.size());exit(5);}
 memcpy(vb.contents,vert.data(),vert.size()*sizeof(Vertex));memcpy(ib.contents,idx.data(),idx.size()*4);
 for(size_t i=hornBegin;i<hornEnd;i++)vert[i].p.y-=lift;
 auto cb=[queue commandBuffer];
 for(int i=0;i<=1;i++){
  auto p=[MTLRenderPassDescriptor renderPassDescriptor];
  p.depthAttachment.texture=i?zbuffer:lightbuffer;p.depthAttachment.clearDepth=1;p.depthAttachment.loadAction=MTLLoadActionClear;p.depthAttachment.storeAction=i?MTLStoreActionDontCare:MTLStoreActionStore;
  if(i){auto c=p.colorAttachments[0];c.texture=beauty;c.loadAction=MTLLoadActionClear;c.storeAction=MTLStoreActionStore;c.clearColor=MTLClearColorMake(.018,.019,.018,65);}
  auto r=[cb renderCommandEncoderWithDescriptor:p];[r setRenderPipelineState:i?shade:depth];[r setDepthStencilState:depthstate];
  [r setVertexBuffer:vb offset:0 atIndex:0];[r setVertexBytes:&f length:sizeof(f) atIndex:1];
  if(i){[r setFragmentBytes:&f length:sizeof(f) atIndex:0];[r setFragmentTexture:lightbuffer atIndex:0];}
  [r drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:idx.size() indexType:MTLIndexTypeUInt32 indexBuffer:ib indexBufferOffset:0];[r endEncoding];
 }
 auto c=[cb computeCommandEncoder];[c setComputePipelineState:finish];[c setBytes:&f length:sizeof(f) atIndex:0];[c setBuffer:output offset:0 atIndex:1];[c setTexture:beauty atIndex:0];
 [c dispatchThreads:MTLSizeMake(w,h,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];[c endEncoding];[cb commit];[cb waitUntilCompleted];check(cb.error);
 }
 fwrite(output.contents,4,w*h,stdout);
}
int main(int argc,char**argv){@autoreleasepool{
 if(argc<5){fprintf(stderr,"studio WIDTH HEIGHT FIRST_FRAME COUNT [duration start voice stop sampling_scale samples [membrane nib quill line]]\n");return 1;}
 int w=atoi(argv[1]),h=atoi(argv[2]),first=atoi(argv[3]),count=atoi(argv[4]);if(argc>=9){duration=atof(argv[5]);start=atof(argv[6]);voice=atof(argv[7]);stop=atof(argv[8]);}float scale=argc>9?atof(argv[9]):1.35;
 if(argc>=15){membraneAt=atof(argv[11]);quillAt=atof(argv[12]);quillMoving=atof(argv[13]);lineAt=atof(argv[14]);}
 samples=argc>10?atoi(argv[10]):1;initgpu(w,h,w*scale,h*scale);buildStatic();hornEnd=vert.size();baseN=vert.size();baseI=idx.size();
 auto t=chrono::steady_clock::now();
 for(int i=0;i<count;i++){@autoreleasepool{render(w,h,(first+i)/24.f);
 if(i%24==0||i==count-1)fprintf(stderr,"frame %d/%d [%.2fs, %.1ffps]\n",i+1,count,chrono::duration<double>(chrono::steady_clock::now()-t).count(),(i+1)/chrono::duration<double>(chrono::steady_clock::now()-t).count());}}
 return 0;
}}
