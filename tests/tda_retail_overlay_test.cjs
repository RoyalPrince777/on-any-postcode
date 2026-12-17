'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'static/tda_mitcham_retail.js'), 'utf8');
const map = JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/tda_mitcham_retail_osm.json'),'utf8'));
const meshes = [];
const scene = {getMeshByName(name) { return meshes.find(m => m.name === name); }};
class Texture { getContext() { return {fillRect(){},fillText(){}}; } update() {} }
class Material { constructor() { this.backFaceCulling=true; } }
class Vector { constructor(x,y,z) { this.x=x;this.y=y;this.z=z; } }
const BABYLON = {
  EngineStore:{LastCreatedScene:scene}, DynamicTexture:Texture,StandardMaterial:Material,Vector3:Vector,
  MeshBuilder:{CreatePlane(name,shape) {const mesh={name,shape,rotation:{}};meshes.push(mesh);return mesh;}}
};
const box={BABYLON,MITCHAM:map,document:{readyState:'complete'}};
box.window=box;
vm.runInNewContext(source,box,{filename:'tda_mitcham_retail.js'});
assert.deepEqual(Array.from(box.OAP_TDA_RETAIL.recoveredRetail(map),s=>s.name).sort(),['Asda','Hoo Hing','Lidl']);
assert.equal(box.__tdaRetailDiagnostics().rendered,3);
assert.equal(box.__tdaRetailDiagnostics().entrancesVerified,0);
assert.equal(meshes.length,3);
for(const mesh of meshes) {
  assert.equal(mesh.metadata.entranceEnabled,false);
  assert.equal(mesh.metadata.collisionVerified,false);
  assert.ok(Number.isFinite(mesh.position.x) && Number.isFinite(mesh.position.z));
}
box.OAP_TDA_RETAIL.attach();
assert.equal(meshes.length,3,'duplicate scene insertion');
// Loading may dispatch tda:ready before scene/map geometry is populated.
// A later readiness event must retry without creating duplicate meshes.
const retryMeshes=[];
const delayedScene={getMeshByName(name){return retryMeshes.find(m=>m.name===name);}};
const lateBox={
  BABYLON:{
    ...BABYLON,
    EngineStore:{LastCreatedScene:delayedScene},
    MeshBuilder:{CreatePlane(name,shape){const mesh={name,shape,rotation:{}};retryMeshes.push(mesh);return mesh;}}
  },
  MITCHAM:{buildings:[]},
  document:{readyState:'complete'},
  addEventListener(event,fn){if(event==='tda:ready') this.onReady=fn;}
};
lateBox.window=lateBox;
vm.runInNewContext(source,lateBox,{filename:'tda_mitcham_retail.js'});
assert.equal(lateBox.__tdaRetailDiagnostics().ready,false,'empty map must not lock rendering');
assert.equal(lateBox.__tdaRetailDiagnostics().rendered,0);
lateBox.MITCHAM={buildings:map.buildings.slice(0,1)};
lateBox.onReady();
assert.equal(lateBox.__tdaRetailDiagnostics().rendered,1);
assert.equal(lateBox.__tdaRetailDiagnostics().ready,false,'partial map is not full retail readiness');
lateBox.MITCHAM=map;
lateBox.onReady();
assert.equal(lateBox.__tdaRetailDiagnostics().rendered,3,'world-ready retry should render facades');
assert.equal(lateBox.__tdaRetailDiagnostics().ready,true,'full verified catalogue may report ready');
lateBox.onReady();
assert.equal(retryMeshes.length,3,'world-ready retry must be idempotent');
lateBox.BABYLON.EngineStore.LastCreatedScene=null;
lateBox.onReady();
assert.equal(lateBox.__tdaRetailDiagnostics().ready,false,'missing scene must clear stale readiness');
assert.equal(lateBox.__tdaRetailDiagnostics().rendered,0);
lateBox.BABYLON.EngineStore.LastCreatedScene=delayedScene;
lateBox.onReady();
assert.equal(lateBox.__tdaRetailDiagnostics().rendered,3);
assert.equal(retryMeshes.length,3);
const renamed=structuredClone(map);
renamed.buildings.find(b=>b.id==='95894491').tags.name='Not Asda';
assert.equal(box.OAP_TDA_RETAIL.recoveredRetail(renamed).length,2);
const shifted=structuredClone(map);
shifted.buildings.find(b=>b.id==='95894493').points=shifted.buildings.find(b=>b.id==='95894493').points.map(p=>[p[0]+100,p[1]+100]);
assert.equal(box.OAP_TDA_RETAIL.recoveredRetail(shifted).length,2);
console.log('TDA_RETAIL_SOURCE_FACADE_AND_FAIL_CLOSED_TEST_PASS');
