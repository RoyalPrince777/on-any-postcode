/* TDA Mitcham: render only OSM-confirmed retail facades in the existing scene.
 * Load AFTER game.js. No game state, movement, save, or collision overrides.
 * An entrance is never actionable until a separate collision acceptance passes.
 */
(function (root) {
  'use strict';
  const source = Object.freeze({
    '95689883': {name:'Lidl',shop:'supermarket',anchor:[-109.61,224.50],approach:null,footway:10.69,status:'blocked_geometry'},
    '95894491': {name:'Asda',shop:'supermarket',anchor:[-295.25,382.64],approach:[-297.40,380.12],footway:3.30,status:'candidate_requires_runtime_collision_test'},
    '95894493': {name:'Hoo Hing',shop:'supermarket',anchor:[-260.46,479.24],approach:[-263.21,483.72],footway:5.26,status:'candidate_requires_runtime_collision_test'}
  });
  const finitePoint = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
  function inPolygon(p, polygon) {
    let inside=false;
    for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
      const a=polygon[i],b=polygon[j];
      if((a[1]>p[1]) !== (b[1]>p[1]) &&
        p[0] < (b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]) inside=!inside;
    }
    return inside;
  }
  function facadeOnBoundary(points, anchor) {
    if(!Array.isArray(points)||points.length<4||!finitePoint(anchor)||!points.every(finitePoint)) return null;
    let best=null;
    for(let i=1;i<points.length;i++){
      const a=points[i-1],b=points[i],dx=b[0]-a[0],dz=b[1]-a[1],len2=dx*dx+dz*dz;
      if(len2<2.25) continue;
      const t=Math.max(0,Math.min(1,((anchor[0]-a[0])*dx+(anchor[1]-a[1])*dz)/len2));
      const p=[a[0]+t*dx,a[1]+t*dz],d=Math.hypot(anchor[0]-p[0],anchor[1]-p[1]);
      if(!best||d<best.distance) best={point:p,distance:d,normal:[-dz/Math.sqrt(len2),dx/Math.sqrt(len2)]};
    }
    if(!best||best.distance>0.5) return null;
    const n=best.normal,p=best.point;
    if(inPolygon([p[0]+n[0]*0.5,p[1]+n[1]*0.5],points)) best.normal=[-n[0],-n[1]];
    return best;
  }
  function recoveredRetail(map) {
    if(!map||!Array.isArray(map.buildings)) return [];
    const found=new Set(),out=[];
    for(const b of map.buildings){
      const id=String(b&&b.id),item=source[id];
      if(!item||found.has(id)||!b.tags||b.tags.name!==item.name||b.tags.shop!==item.shop) continue;
      const facade=facadeOnBoundary(b.points,item.anchor);
      if(!facade) continue;
      found.add(id);
      out.push({id,name:item.name,shop:item.shop,facade:facade.point,normal:facade.normal,
        entranceEnabled:false,entranceStatus:item.status,collisionVerified:false});
    }
    return out;
  }
  function renderRetail(scene,B,map) {
    if(!scene||!B||!B.MeshBuilder||!B.DynamicTexture||!B.StandardMaterial||!B.Vector3) return 0;
    let added=0;
    for(const shop of recoveredRetail(map)) {
      const name='OAP-retail-'+shop.id;
      if(scene.getMeshByName&&scene.getMeshByName(name)) continue;
      const texture=new B.DynamicTexture(name+'-label',{width:512,height:128},scene,false);
      const ctx=texture.getContext();
      ctx.fillStyle='#14202a';ctx.fillRect(0,0,512,128);
      ctx.fillStyle='#f6d89b';ctx.font='bold 46px Arial';ctx.textAlign='center';ctx.textBaseline='middle';
      ctx.fillText(shop.name,256,64,472);texture.update();
      const material=new B.StandardMaterial(name+'-material',scene);
      material.diffuseTexture=texture;material.emissiveTexture=texture;material.backFaceCulling=false;
      const plane=B.MeshBuilder.CreatePlane(name,{width:Math.min(7,Math.max(3,shop.name.length*0.7)),height:0.9},scene);
      plane.position=new B.Vector3(shop.facade[0]+shop.normal[0]*0.12,3.2,shop.facade[1]+shop.normal[1]*0.12);
      plane.rotation.y=Math.atan2(shop.normal[0],shop.normal[1]);
      plane.material=material;plane.isPickable=false;
      plane.metadata={osmBuildingId:shop.id,name:shop.name,entranceEnabled:false,collisionVerified:false,entranceStatus:shop.entranceStatus};
      added++;
    }
    return added;
  }
  let rendered=0,ready=false;
  function attach() {
    const B=root.BABYLON,store=B&&B.EngineStore;
    const scene=store&&(store.LastCreatedScene||(store.LastCreatedEngine&&store.LastCreatedEngine.scenes&&store.LastCreatedEngine.scenes[0]));
    if(!scene||!root.MITCHAM||!Array.isArray(root.MITCHAM.buildings)||!scene.getMeshByName) {
      ready=false; rendered=0; return 0;
    }
    // A scene or map can be present before the world finishes loading.
    // Do not lock out subsequent attempts until recovered source geometry exists.
    const shops=recoveredRetail(root.MITCHAM);
    if(!shops.length) { ready=false; rendered=0; return 0; }
    renderRetail(scene,B,root.MITCHAM);
    rendered=shops.filter(shop=>scene.getMeshByName('OAP-retail-'+shop.id)).length;
    // Partial map snapshots are not a completed source recovery. Keep retryable.
    ready=rendered===Object.keys(source).length;
    return rendered;
  }
  root.OAP_TDA_RETAIL=Object.freeze({recoveredRetail,renderRetail,attach});
  root.__tdaRetailDiagnostics=()=>({ready,rendered,entrancesVerified:0});
  if(root.document){
    if(root.document.readyState==='loading') root.document.addEventListener('DOMContentLoaded',attach,{once:true});
    else attach();
    if(root.addEventListener) root.addEventListener('tda:ready',attach);
  }
})(typeof window!=='undefined'?window:globalThis);
