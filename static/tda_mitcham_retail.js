/* TDA Mitcham retail overlay — evidence-backed names only.
 * Load after mitcham-map.js and before game.js in the original bundle.
 * Does not create walkable portals or change gameplay collisions.
 */
(function (root) {
  "use strict";
  const names = Object.freeze({"95689883":"Lidl","95894491":"Asda","95894493":"Hoo Hing"});
  function recoveredRetail(map) {
    if (!map || !Array.isArray(map.buildings)) return [];
    return map.buildings.filter(b =>
      b && Object.prototype.hasOwnProperty.call(names,String(b.id)) &&
      b.tags && b.tags.shop && b.tags.name === names[String(b.id)] &&
      Array.isArray(b.points) && b.points.length >= 4
    ).map(b => ({
      id:String(b.id), name:names[String(b.id)], points:b.points,
      entranceEnabled:false, entranceStatus:"requires_collision_acceptance"
    }));
  }
  root.OAP_TDA_RETAIL = Object.freeze({recoveredRetail});
})(typeof window !== "undefined" ? window : globalThis);
