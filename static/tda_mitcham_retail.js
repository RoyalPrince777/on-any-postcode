/* Source-recovered Mitcham retail data. Entrances are NOT certified. */
(function(root){
"use strict";
const evidence=Object.freeze({
"95689883":{name:"Lidl",shop:"supermarket",facade:[-109.61,224.50],entrance:null,status:"blocked_geometry"},
"95894491":{name:"Asda",shop:"supermarket",facade:[-295.25,382.64],entrance:[-297.4,380.12],status:"candidate_requires_runtime_collision_test"},
"95894493":{name:"Hoo Hing",shop:"supermarket",facade:[-260.46,479.24],entrance:[-263.21,483.72],status:"candidate_requires_runtime_collision_test"}
});
function recoveredRetail(map){
 if(!map||!Array.isArray(map.buildings))return [];
 return map.buildings.flatMap(b=>{
  const item=b&&evidence[String(b.id)];
  if(!item||!b.tags||b.tags.name!==item.name||b.tags.shop!==item.shop||!Array.isArray(b.points)||b.points.length<4)return [];
  return [{id:String(b.id),name:item.name,shop:item.shop,facade:item.facade.slice(),entrance:item.entrance&&item.entrance.slice(),entranceEnabled:false,entranceStatus:item.status}];
 });
}
root.OAP_TDA_RETAIL=Object.freeze({recoveredRetail});
})(typeof window!=="undefined"?window:globalThis);
