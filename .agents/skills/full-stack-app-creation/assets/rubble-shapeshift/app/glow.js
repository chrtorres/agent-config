// HDR render with bloom, so very bright things (the radiant star, glints on crystal facets) glow past the edge of the screen's range.
// The scene is drawn into a half-float target in linear light. A bright pass and a chain of half-size blurs make the glow,
// which is added back before a highlight-rolling tone map (Khronos PBR Neutral: colours under ~0.8 stay as they were).
// Light levels are pre-exposed by the caller (lights and emissive already multiplied by the exposure), so values stay in half-float range.
import * as T from './vendor/three.module.js';

const VERT = 'varying vec2 vUv;void main(){vUv=position.xy*.5+.5;gl_Position=vec4(position.xy,0.,1.);}';
// A tiny stone squashed to nothing can shade as NaN or infinity on one pixel; unchecked, the blur spreads it into a white ball.
const SAFE = 'vec3 safe(vec3 c){return (any(isnan(c))||any(isinf(c))||max(c.r,max(c.g,c.b))>6e4)?vec3(0.):c;}\n';
const DOWN = SAFE + `uniform sampler2D src;uniform vec2 px;uniform float first,thresh,knee;varying vec2 vUv;
vec3 at(vec2 o){return safe(texture2D(src,vUv+o*px).rgb);}
void main(){vec3 c=at(vec2(0))*.125+(at(vec2(-1,-1))+at(vec2(1,-1))+at(vec2(-1,1))+at(vec2(1,1)))*.125+(at(vec2(-2,0))+at(vec2(2,0))+at(vec2(0,-2))+at(vec2(0,2)))*.0625+(at(vec2(-2,-2))+at(vec2(2,-2))+at(vec2(-2,2))+at(vec2(2,2)))*.03125;
if(first>.5){c=min(c,vec3(3000.));float b=max(c.r,max(c.g,c.b)),s=clamp(b-thresh+knee,0.,2.*knee);s=s*s/(4.*knee+1e-4);c*=max(s,b-thresh)/max(b,1e-4);}
gl_FragColor=vec4(c,1.);}`;
const UP = `uniform sampler2D small,big;uniform vec2 px;uniform float spread;varying vec2 vUv;
vec3 at(vec2 o){return texture2D(small,vUv+o*px).rgb;}
void main(){vec3 t=at(vec2(0))*4.+(at(vec2(-1,0))+at(vec2(1,0))+at(vec2(0,-1))+at(vec2(0,1)))*2.+at(vec2(-1,-1))+at(vec2(1,-1))+at(vec2(-1,1))+at(vec2(1,1));
gl_FragColor=vec4(texture2D(big,vUv).rgb+t/16.*spread,1.);}`;
const OUT = SAFE + `uniform sampler2D scene,bloom;uniform float strength;varying vec2 vUv;
vec3 neutral(vec3 c){float x=min(c.r,min(c.g,c.b)),o=x<.08?x-6.25*x*x:.04;c-=o;float p=max(c.r,max(c.g,c.b));if(p<.76)return c;float d=.24,n=1.-d*d/(p+d-.76);c*=n/p;float g=1.-1./(.15*(p-n)+1.);return mix(c,vec3(n),g);}
vec3 srgb(vec3 c){return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
void main(){vec3 c=safe(texture2D(scene,vUv).rgb)+safe(texture2D(bloom,vUv).rgb)*strength;gl_FragColor=vec4(srgb(clamp(neutral(max(c,0.)),0.,1.)),1.);}`;

export function createGlow(renderer, {levels = 6, thresh = 1, knee = .5, strength = .35, spread = 1} = {}) {
  const rt = (o = {}) => new T.WebGLRenderTarget(1, 1, {type: T.HalfFloatType, depthBuffer: false, ...o});
  const hdr = rt({depthBuffer: true, samples: 4}), down = Array.from({length: levels}, () => rt()), up = Array.from({length: levels - 1}, () => rt());
  const cam = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1), quad = new T.Mesh(new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3)));
  quad.frustumCulled = false; const box = new T.Scene(); box.add(quad);
  const mat = (frag, u) => new T.ShaderMaterial({vertexShader: VERT, fragmentShader: frag, uniforms: u, depthTest: false, depthWrite: false});
  const dm = mat(DOWN, {src: {value: null}, px: {value: new T.Vector2()}, first: {value: 0}, thresh: {value: thresh}, knee: {value: knee}});
  const um = mat(UP, {small: {value: null}, big: {value: null}, px: {value: new T.Vector2()}, spread: {value: spread}});
  const om = mat(OUT, {scene: {value: hdr.texture}, bloom: {value: null}, strength: {value: strength}});
  const pass = (m, target) => { quad.material = m; renderer.setRenderTarget(target); renderer.render(box, cam); };
  const glow = {
    strength: om.uniforms.strength, thresh: dm.uniforms.thresh,
    setSize(w, h) { hdr.setSize(w, h); let x = w, y = h; for (let i = 0; i < levels; i++) { x = Math.max(1, x >> 1); y = Math.max(1, y >> 1); down[i].setSize(x, y); if (i < levels - 1) up[i].setSize(x, y); } },
    render(scene, camera) {
      renderer.setRenderTarget(hdr); renderer.render(scene, camera);
      let src = hdr.texture; for (let i = 0; i < levels; i++) { dm.uniforms.src.value = src; dm.uniforms.px.value.set(1 / (i ? down[i - 1].width : hdr.width), 1 / (i ? down[i - 1].height : hdr.height)); dm.uniforms.first.value = i ? 0 : 1; pass(dm, down[i]); src = down[i].texture; }
      for (let i = levels - 2; i >= 0; i--) { const s = i === levels - 2 ? down[i + 1] : up[i + 1]; um.uniforms.small.value = s.texture; um.uniforms.big.value = down[i].texture; um.uniforms.px.value.set(1 / s.width, 1 / s.height); pass(um, up[i]); }
      om.uniforms.bloom.value = up[0].texture; pass(om, null);
    },
  };
  return glow;
}
