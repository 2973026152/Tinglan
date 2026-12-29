const ico=(n,s=19)=>'<svg aria-hidden="true" width="'+s+'" height="'+s+'" viewBox="0 0 256 256" fill="currentColor"><use href="#i-'+n+'"/></svg>';
function cover(){return '<span>项目库</span>'}
const paints=[
 ['#e5dcfc','#504370','#9488be','#7457d7','#f1edff','#7463dc'],
 ['#d5e8fa','#273b60','#526e92','#406ba9','#e7f2ff','#528def'],
 ['#ffd6e7','#86405c','#e08499','#a73769','#fff0f6','#dd658f'],
 ['#ffe7c4','#b76736','#f8c26e','#a35615','#fff3dd','#e39739'],
 ['#caefe9','#245754','#6ca6a3','#127461','#def6ef','#30ac92'],
 ['#f5d4cf','#693a37','#b56e65','#a34442','#ffefed','#df726b']]
function color(name){let p=['旁白'].indexOf(name);return paints[p<0?name.charCodeAt(0)%5+1:p]}
