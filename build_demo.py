"""Create a standalone interactive sample. Do not include this in the actual clients."""

import base64
import json
import re
from pathlib import Path

from sample_readings import fixture

web = Path("web")
html = (web / "index.html").read_text()
css = (web / "theme.css").read_text()
js = (web / "app.js").read_text()
rig = (
    "data:image/svg+xml;base64,"
    + base64.b64encode((web / "rig.svg").read_bytes()).decode()
)
html = re.sub("<link [^>]+/>|<script defer.*?</script>", "", html)
html = html.replace(
    "<title>Pulse · PC monitor</title>",
    """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Pulse · Interactive sample</title>""",
)
html = html.replace("</head>", "<style>" + css + "</style></head>").replace(
    "/rig.svg", rig
)
js = js[: js.index("async function poll(")]
js = js.replace('? "Live"', '? "Demo"').replace(
    '"1 s updates  ·  " + elapsed + " ms"', '"Simulated readings"'
)
js += """
const example=EXAMPLE_DATA;
const readings=example.history.slice();
const startTime=Date.now()/1000;
example.machine.boot=startTime-15500;
example.alerts[0].at=Date.now()-120000;
example.rows.forEach(row=>row[4]=startTime-3500);
function frame() {
  if(document.hidden)return;
  sampleTime=Date.now();
  status="Live";
  readings.push(readings.shift());
  const [c,m,d,n,g,p,w,t,u]=readings[readings.length-1];
  const rows=example.rows.map(r=>[r[0],r[1],Math.round(10*r[2]*c/28)/10,...r.slice(3)]);
  snapshot={...example,rows,history:readings,cpu:c,ram:m,gpu:[g,w,u],package:[p,t],
    rates:[n*.8,n*.2,d*.7,d*.3],cards:[[example.cards[0][0],g,w,u,4300,12288,45]],
    sensors:[example.sensors[0],['/cpu/0/temp/0','CPU package','Temperature',t]]};
  $("host").textContent=example.host;
  render(snapshot);paint();
}
$("sheet").onclose=()=>selection=null;
$("state").onclick=()=>{
  $("title").textContent="Offline preview";
  $("details").replaceChildren(element("p","These sample readings let you explore Pulse without a connected PC. No commands or network requests are sent."));
  $("actions").replaceChildren();
  selection=null;
  $("sheet").showModal();
};
function restart(){frame();}
document.addEventListener("visibilitychange",frame);
window.addEventListener("resize",frame);
frame();
setInterval(frame,1000);
""".replace("EXAMPLE_DATA", json.dumps(fixture(), ensure_ascii=False))
Path("Pulse-Demo.html").write_text(
    html.replace("</body>", "<script>" + js + "</script></body>")
)
