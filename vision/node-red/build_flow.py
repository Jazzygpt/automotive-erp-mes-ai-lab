"""Regenerate the importable flow from the separately reviewable functions."""
import json
from pathlib import Path
p=Path(__file__).parent
flow=[
 {'id':'vision-tab','type':'tab','label':'Vision inspection → MES','disabled':False,'info':'Configure existing MQTT and PostgreSQL connections before deploying. Uses application-level DB acknowledgements; no production count updates.'},
 {'id':'vision-note','type':'comment','z':'vision-tab','name':'Configure broker + MES DB, run SQL migration first','x':340,'y':60,'wires':[]},
 {'id':'vision-in','type':'mqtt in','z':'vision-tab','name':'Inspection result','topic':'factory/lab/cell01/inspection/result','qos':'1','datatype':'utf8','broker':'vision-broker','nl':False,'rap':False,'rh':0,'inputs':0,'x':140,'y':140,'wires':[['vision-validate']]},
 {'id':'vision-validate','type':'function','z':'vision-tab','name':'Validate + parameterised insert','func':(p/'validate.js').read_text(),'outputs':2,'timeout':0,'noerr':0,'initialize':'','finalize':'','libs':[],'x':410,'y':140,'wires':[['vision-pg'],['vision-rejected']]},
 {'id':'vision-pg','type':'postgresql','z':'vision-tab','name':'MES inspection_results','query':'','postgreSQLConfig':'vision-db','split':False,'rowsPerMsg':1,'outputs':1,'x':700,'y':140,'wires':[['vision-ack']]},
 {'id':'vision-ack','type':'function','z':'vision-tab','name':'Acknowledge stored result','func':(p/'ack.js').read_text(),'outputs':1,'timeout':0,'noerr':0,'initialize':'','finalize':'','libs':[],'x':420,'y':240,'wires':[['vision-out','vision-stored']]},
 {'id':'vision-out','type':'mqtt out','z':'vision-tab','name':'MES acknowledgement','topic':'factory/lab/cell01/inspection/ack','qos':'1','retain':'false','broker':'vision-broker','x':710,'y':240,'wires':[]},
 {'id':'vision-stored','type':'debug','z':'vision-tab','name':'MES stored','active':True,'tosidebar':True,'console':False,'tostatus':False,'complete':'payload','targetType':'msg','x':710,'y':300,'wires':[]},
 {'id':'vision-rejected','type':'debug','z':'vision-tab','name':'Rejected event','active':True,'tosidebar':True,'console':False,'tostatus':False,'complete':'payload','targetType':'msg','x':700,'y':380,'wires':[]},
 {'id':'vision-catch','type':'catch','z':'vision-tab','name':'Database error','scope':['vision-pg'],'uncaught':False,'x':160,'y':440,'wires':[['vision-error']]},
 {'id':'vision-error','type':'debug','z':'vision-tab','name':'DB error — relay retains result','active':True,'tosidebar':True,'console':False,'tostatus':False,'complete':'error.message','targetType':'msg','x':470,'y':440,'wires':[]},
 {'id':'vision-broker','type':'mqtt-broker','name':'CONFIGURE existing broker','broker':'localhost','port':'1883','clientid':'zebline-vision-nodered','autoConnect':True,'usetls':False,'protocolVersion':'4','keepalive':'60','cleansession':True,'autoUnsubscribe':True,'birthTopic':'','closeTopic':'','willTopic':''},
 {'id':'vision-db','type':'postgreSQLConfig','name':'CONFIGURE existing MES database','host':'localhost','hostFieldType':'str','port':'5432','portFieldType':'num','database':'mes','databaseFieldType':'str','ssl':'false','sslFieldType':'bool','applicationName':'zebline-vision','applicationNameType':'str','max':'3','maxFieldType':'num','idle':'1000','idleFieldType':'num','connectionTimeout':'10000','connectionTimeoutFieldType':'num','user':'','userFieldType':'str','password':'','passwordFieldType':'str'}
]
(p/'inspection-flow.json').write_text(json.dumps(flow,indent=2)+'\n')
