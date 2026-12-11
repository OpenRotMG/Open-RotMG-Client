package {
 import flash.display.Sprite;import flash.geom.Matrix3D;import flash.geom.Utils3D;
 public class Test extends Sprite {
  private function nums(values:Array, fixed:Boolean=false):Vector.<Number>{var out:Vector.<Number>=Vector.<Number>(values);out.fixed=fixed;return out;}
  private function run(label:String,m:Matrix3D,verts:Vector.<Number>,projected:Vector.<Number>,uvts:Vector.<Number>):void{
   try{Utils3D.projectVectors(m,verts,projected,uvts);trace(label+' ok');}catch(error:Error){trace(label+' '+error.errorID+' '+error);}
   trace('  verts '+verts+'\n  projected '+projected+' ('+(projected?projected.length:-1)+')\n  uvts '+uvts+' ('+(uvts?uvts.length:-1)+')');
  }
  public function Test(){
   var m:Matrix3D=new Matrix3D(nums([0.1,0.2,0,0.3, 1.7,-0.9,0,0.25, 0.33,1.1,1,0.7, 12.5,-7.25,0,2.2]));
   run('normal',m,nums([1,2,3,-4.5,0.125,1e10]),new Vector.<Number>(),new Vector.<Number>());
   run('short',m,nums([1,2,3,4,5,6]),nums([9]),nums([7,8]));
   run('long',m,nums([1,2,3]),nums([9,9,9,9,9]),nums([7,7,7,7,7]));
   run('verts7',m,nums([1,2,3,4,5,6,7]),new Vector.<Number>(),new Vector.<Number>());
   run('verts4',m,nums([1,2,3,4]),new Vector.<Number>(),new Vector.<Number>());
   run('verts2',m,nums([1,2]),new Vector.<Number>(),new Vector.<Number>());
   run('nan',m,nums([NaN,Infinity,-0]),new Vector.<Number>(),new Vector.<Number>());
   var w0:Matrix3D=new Matrix3D(nums([1,0,0,0, 0,1,0,0, 0,0,1,1, 0,0,0,0]));
   run('w0',w0,nums([1,2,0, 0,0,0, -3,4,0, 1,1,-0]),new Vector.<Number>(),new Vector.<Number>());
   run('fixedEnough',m,nums([1,2,3]),nums([0,0],true),nums([0,0,0],true));
   run('fixedProjectedShort',m,nums([1,2,3]),nums([0],true),new Vector.<Number>());
   run('fixedUvtsShort',m,nums([1,2,3]),new Vector.<Number>(),nums([0],true));
   run('fixedVerts4',m,nums([1,2,3,4]),nums([5,6],true),new Vector.<Number>());
   run('nullM',null,nums([1,2,3]),new Vector.<Number>(),new Vector.<Number>());
   run('nullVerts',m,null,new Vector.<Number>(),new Vector.<Number>());
   run('nullProjected',m,nums([1,2,3]),null,new Vector.<Number>());
   run('nullUvts',m,nums([1,2,3]),new Vector.<Number>(),null);
   var shared:Vector.<Number>=nums([1,2,3,4,5,6]);
   run('aliasVertsUvts',m,shared,new Vector.<Number>(),shared);
   shared=nums([1,2,3,4,5,6]);
   run('aliasVertsProjected',m,shared,shared,new Vector.<Number>());
   shared=new Vector.<Number>();
   run('aliasOutputs',m,nums([1,2,3,4,5,6]),shared,shared);
   trace('COMPLETE');
  }
 }
}
