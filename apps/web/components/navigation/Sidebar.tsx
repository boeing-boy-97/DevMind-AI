const links = [["Overview","/dashboard"],["Projects","/projects"],["Build Studio","/build"],["Engineering Studio","/engineering"],["Agent Command Center","/agents"],["Debug Center","/debugging"],["Testing Lab","/testing"],["Security Center","/security"],["Performance Lab","/performance"],["DevOps Center","/devops"],["Monitoring","/monitoring"],["Knowledge Center","/knowledge"],["Settings","/settings"]];
export default function Sidebar(){
  return (<nav className="sidebar"><h1>DevMind AI</h1><div className="sub">Autonomous Engineering OS</div>{links.map(([l,h])=>(<a key={h} href={h}>{l}</a>))}<div style={{marginTop:24,color:"#9ca3af",fontSize:12}}>Mode A: Build new · Mode B: Engineer existing</div></nav>);
}
