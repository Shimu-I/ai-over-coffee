three.min.js holds the parts of three.js 0.188.0 (MIT, see three-LICENSE.txt) that cup.js uses.
To make it again, in an empty folder:
  npm i three@0.188.0 esbuild
  echo "export {ACESFilmicToneMapping,BoxGeometry,CanvasTexture,CatmullRomCurve3,CircleGeometry,Color,CylinderGeometry,DirectionalLight,DoubleSide,Group,HemisphereLight,LatheGeometry,Mesh,MeshBasicMaterial,MeshPhysicalMaterial,PerspectiveCamera,PlaneGeometry,PMREMGenerator,RingGeometry,Scene,SphereGeometry,Sprite,SpriteMaterial,SRGBColorSpace,TubeGeometry,Vector2,Vector3,WebGLRenderer} from 'three';" > entry.js
  npx esbuild entry.js --bundle --minify --format=esm --outfile=three.min.js
