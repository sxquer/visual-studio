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
struct Vertex{V p,n,raw;F data;};
struct Frame {V eye,right,up,front,light,lright,lup; F proj,phase,dims,lightdim,lens;};
vector<Vertex> vert;
vector<unsigned> idx;
V unit(V v){return simd_normalize(v);}
V crossp(V v,V w){return simd_cross(v,w);}
float sat(float a){return clamp(a,0.f,1.f);}
float smooth(float a,float b,float x){float t=sat((x-a)/(b-a));return t*t*(3-2*t);}
float mix(float x,float y,float t){return x+t*(y-x);}
V mix(V x,V y,float t){return x+t*(y-x);}
void face(unsigned a,unsigned b,unsigned c,unsigned d){idx.insert(idx.end(),{a,b,c,a,c,d});}
enum Mat {TABLE,ARCHIVE,OFFER,EDGE};
void vertex(V p,V n,V raw,Mat mat,float a=0,float b=0,float c=0){vert.push_back({p,n,raw,{float(mat),a,b,c}});}
// Units are cm. A small radius is machined into the round-over of the table.
const float deck=13.37f, deskYaw=.072f;
void buildStatic(){
 auto rib=[&](float z,float y,float angle){
   int a=vert.size();
   for(float x:{-180.f,180.f}){
    V p={x,y,z-deskYaw*x};
    vertex(p,unit(V{deskYaw*sinf(angle),cosf(angle),sinf(angle)}),p,TABLE);
   }if(a)face(a-2,a-1,a+1,a);
 };
 rib(-180,0,0);
 for(int i=0;i<=30;i++){float a=tau*.25*i/30; rib(deck-.48+.48*sinf(a),-.48+.48*cosf(a),a);}
 rib(deck,-3.4,tau/4);
 for(int i=1;i<=20;i++){float a=tau*.25*(1+i/20.f); rib(deck-.22+.22*sinf(a),-3.4+.22*cosf(a),a);}
}
float duration=13.7,start=5,voice=3.7,stop=24;
float slide=0,sec=0;
struct Sheet{float x,z,yaw,w,h;};
Sheet old={-5.45,-2.6,-.169,23.6,21.24},blank;
void paper(Sheet g,bool offer){
 const int n=220,m=196;
 float phase=(sec-start)/voice;
 float momentum=sin(tau*.5f*slide);
 float settle=max(sec-start-voice+.42f,0.f);
 float nod=expf(-5.4f*settle)*sinf(settle*17.f);
 V right={cosf(g.yaw),0,sinf(g.yaw)},toward=crossp(right,Y);
 unsigned id=vert.size();
 for(int i=0;i<=n;i++){
  float u=i/float(n),x=(u-.5)*g.w;
  float y=0,z=0,step=g.h/m;
  // Integrate the varying tangent through the bend; the fibres keep their length.
  for(int j=0;j<=m;j++){
   float v=j/float(m),p=v*g.h;
   if(offer){
    float h=1-(1-v+.5f/m)*g.h/31.6f;
    float b=smooth(.655f,.997f,h);
    float slope=.009f*sinf(h*11+u*3)+.006f*cosf(h*33-u*8);
    slope+=.03f*sinf(14*h-7*slide+u*3)*momentum;
    slope+=b*(.220f+.263f*(1-u)*(1-u)+.12f*powf(u,5)+.089f*momentum+.043f*nod);
    slope-=.157f*smooth(.93,1,h);
    if(j){z+=step*cosf(slope);y+=step*sinf(slope);}
   }else{
    y=.064f+.021f*sinf(9*u+16*v)+.012f*cosf(32*u-4*v)+.016f*sinf(7*u+2*v)
      +.28f*powf(1-u,18)*(.63f+.35f*cosf(v*6))+.11f*powf(v,16)*(.56f+.33f*cosf(17*u+1));
    z=p;
   }
   float fibre=.005f*sinf(88*u+39*v)+.002f*cosf(203*u-7*v);
   float trim=(.013*sinf(46*u)+.008f*cosf(107*u)+.013f*sinf(i*19.5f))*powf(v,33);
   float trimx=.009f*cosf(j*13.f+i/30)+.006f*cosf(180*v);
   float height=y+fibre;
   if(offer)height+=.296f+.037f*cosf(9*u)+.29f*momentum+(.66f+.22f*sinf(6*u+phase*3)*momentum)*powf(1-v,3);
   V a=V{g.x,height,g.z}+right*(x+trimx)+toward*(z-.5f*g.h+trim);
   vertex(a,Y,V{u,v,0},offer?OFFER:ARCHIVE);
   auto k=vert.size()-1;
   if(i&&j)face(k-m-2,k-1,k,k-m-1);
  }
 }
 auto ix=[&](int i,int j){return id+clamp(i,0,n)*(m+1)+clamp(j,0,m);};
 for(int i=0;i<=n;i++)for(int j=0;j<=m;j++){
    V x=vert[ix(i+1,j)].p-vert[ix(i-1,j)].p;
    V z=vert[ix(i,j+1)].p-vert[ix(i,j-1)].p;
    vert[ix(i,j)].n=unit(crossp(z,x));
 }
 auto solid=[&](int a,int b){
  V pa=vert[a].p,pb=vert[b].p;
  V norm=unit(crossp(Y,pb-pa));
  unsigned k=vert.size();float d=offer?.034f:.022f;
  for(auto h:{pa,pb,pb-Y*d,pa-Y*d})vertex(h,norm,h,EDGE,offer?1:0);
  face(k,k+1,k+2,k+3);
 };
 for(int i=0;i<n;i++){solid(ix(i+1,m),ix(i,m));solid(ix(i,0),ix(i+1,0));}
 for(int j=0;j<m;j++){solid(ix(n,j),ix(n,j+1));solid(ix(0,j+1),ix(0,j));}
}
void buildDynamic(){paper(blank,true);}
Frame setup(float t,int w,int h){
 sec=t;
 float a=sat((t-start)/voice);
 // Ease out a little earlier; finish the gesture and leave the question alone.
 slide=smooth(0,1,a+.065f*sinf(tau*.5f*a));
 float lean=.22f*smooth(-1,start+voice*.43,t)+.78f*smooth(start-.53,start+voice,t);
 blank={mix(18.,9.7,slide)+.4f*sinf(slide*tau),mix(-45.25,-8.0,slide),
        mix(.235,.101,slide)-.060f*sinf(slide*tau*.5f),20.9,46.5};
 Frame f{};
 V look={mix(-1.13f,1.38f,lean),0,mix(-.53f,2.45f,lean)};
 float dist=mix(55.5,53.4,lean),el=mix(.773,.558,lean);
 f.eye=look+unit(V{-.009f,sinf(el),cosf(el)})*dist;
 f.front=unit(look-f.eye);
 f.right=unit(crossp(f.front,Y));f.up=unit(crossp(f.right,f.front));
 f.light=unit(V{.73f,.64f,-.7f});f.lright=unit(crossp(-f.light,Y));f.lup=unit(crossp(f.lright,-f.light));
 float rack=smooth(.39f,.991f,a);
 V focus=mix(V{-3.4f,.1f,-5.f},V{4.1f,1.8f,13.9f},rack);
 f.proj={4.95f,h/(float)w,simd_dot(focus-f.eye,f.front),mix(17,28.5,rack)};
 f.phase={old.x,old.z,cosf(old.yaw),sinf(old.yaw)};
 f.dims={float(w),float(h),t,slide};
 f.lightdim={blank.x,blank.z,cosf(blank.yaw),sinf(blank.yaw)};
 return f;
}
id<MTLTexture> doc;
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
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm_sRGB width:1100 height:990 mipmapped:NO];
 td.storageMode=MTLStorageModeShared;td.usage=MTLTextureUsageShaderRead;doc=[gpu newTextureWithDescriptor:td];
 NSData *data=[NSData dataWithContentsOfFile:@"label.rgba"];assert(data.length==1100*990*4);
 [doc replaceRegion:MTLRegionMake2D(0,0,1100,990) mipmapLevel:0 withBytes:data.bytes bytesPerRow:4400];
 NSString*source=[NSString stringWithContentsOfFile:@"surface.metal" encoding:NSUTF8StringEncoding error:&err];check(err);
 lib=[gpu newLibraryWithSource:source options:nil error:&err];check(err);
 shade=pipe(false);depth=pipe(true);
 finish=[gpu newComputePipelineStateWithFunction:[lib newFunctionWithName:@"grade"] error:&err];check(err);
 lightbuffer=tex(4096,4096,MTLPixelFormatDepth32Float);
 zbuffer=tex(sw,sh,MTLPixelFormatDepth32Float);
 beauty=tex(sw,sh,MTLPixelFormatRGBA16Float);
 auto ds=[MTLDepthStencilDescriptor new];ds.depthCompareFunction=MTLCompareFunctionLess;ds.depthWriteEnabled=YES;
 depthstate=[gpu newDepthStencilStateWithDescriptor:ds];
 vb=[gpu newBufferWithLength:32<<20 options:MTLResourceStorageModeShared];ib=[gpu newBufferWithLength:16<<20 options:MTLResourceStorageModeShared];
 output=[gpu newBufferWithLength:w*h*4 options:MTLResourceStorageModeShared];
}
int baseN,baseI;
void render(int w,int h,float time,int count){
 // 172.8° shutter. Integrate the moving edge, light and shadow together.
 for(int j=0;j<count;j++){@autoreleasepool{
 float t=time+.48f*((j+.5f)/count-.5f)/24.f;
 auto f=setup(t,w,h);
 f.lens={float(j),float(count),time,0};vert.resize(baseN);idx.resize(baseI);buildDynamic();
 if(vert.size()*sizeof(Vertex)>vb.length || idx.size()*4>ib.length){fprintf(stderr,"increase buffer %lu %lu\n",vert.size(),idx.size());exit(5);}
 memcpy(vb.contents,vert.data(),vert.size()*sizeof(Vertex));memcpy(ib.contents,idx.data(),idx.size()*4);
 auto cb=[queue commandBuffer];
 for(int i=0;i<=1;i++){
  auto p=[MTLRenderPassDescriptor renderPassDescriptor];
  p.depthAttachment.texture=i?zbuffer:lightbuffer;p.depthAttachment.clearDepth=1;p.depthAttachment.loadAction=MTLLoadActionClear;p.depthAttachment.storeAction=i?MTLStoreActionDontCare:MTLStoreActionStore;
  if(i){auto c=p.colorAttachments[0];c.texture=beauty;c.loadAction=MTLLoadActionClear;c.storeAction=MTLStoreActionStore;c.clearColor=MTLClearColorMake(.006,.003,.002,68);}
  auto r=[cb renderCommandEncoderWithDescriptor:p];[r setRenderPipelineState:i?shade:depth];[r setDepthStencilState:depthstate];
  [r setVertexBuffer:vb offset:0 atIndex:0];[r setVertexBytes:&f length:sizeof(f) atIndex:1];
  if(i){[r setFragmentBytes:&f length:sizeof(f) atIndex:0];[r setFragmentTexture:lightbuffer atIndex:0];[r setFragmentTexture:doc atIndex:1];}
  [r drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:idx.size() indexType:MTLIndexTypeUInt32 indexBuffer:ib indexBufferOffset:0];[r endEncoding];
 }
 auto c=[cb computeCommandEncoder];[c setComputePipelineState:finish];[c setBytes:&f length:sizeof(f) atIndex:0];[c setBuffer:output offset:0 atIndex:1];[c setTexture:beauty atIndex:0];
 [c dispatchThreads:MTLSizeMake(w,h,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];[c endEncoding];[cb commit];[cb waitUntilCompleted];check(cb.error);
 }}
 fwrite(output.contents,4,w*h,stdout);
}
int main(int argc,char**argv){@autoreleasepool{
 if(argc<5){fprintf(stderr,"sheet WIDTH HEIGHT FIRST_FRAME COUNT [duration start travel fps spatial_scale temporal_samples]\n");return 1;}
 int w=atoi(argv[1]),h=atoi(argv[2]),first=atoi(argv[3]),count=atoi(argv[4]);if(argc>=9){duration=atof(argv[5]);start=atof(argv[6]);voice=atof(argv[7]);stop=atof(argv[8]);}float scale=argc>9?atof(argv[9]):1.35;
 initgpu(w,h,w*scale,h*scale);buildStatic();paper(old,false);baseN=vert.size();baseI=idx.size();
 auto t=chrono::steady_clock::now();
 for(int i=0;i<count;i++){@autoreleasepool{float time=(first+i)/24.f;
 int samples=time<start-.1f||time>start+voice+.33f?1:argc>10?atoi(argv[10]):1;
 render(w,h,time,samples);
 if(i%24==0||i==count-1)fprintf(stderr,"frame %d/%d [%.2fs, %.1ffps]\n",i+1,count,chrono::duration<double>(chrono::steady_clock::now()-t).count(),(i+1)/chrono::duration<double>(chrono::steady_clock::now()-t).count());}}
 return 0;
}}
