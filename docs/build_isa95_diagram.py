"""Generate the one-page vector PDF. Requires reportlab."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os

font_dir = Path(os.getenv('ZEBLINE_FONT_DIR', '/usr/share/fonts/truetype/dejavu'))
pdfmetrics.registerFont(TTFont('ZeblineSans', str(font_dir / 'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('ZeblineSansBold', str(font_dir / 'DejaVuSans-Bold.ttf')))

OUT = Path(__file__).with_name('Zebline_ISA95_Architecture.pdf')
c = canvas.Canvas(str(OUT), pagesize=landscape(A4))
W,H=landscape(A4)
navy=HexColor('#122438');muted=HexColor('#536578');teal=HexColor('#007E87')
blue=HexColor('#2463A4');border=HexColor('#D3DFE8');light=HexColor('#F4F7FA')

def text(x,y,value,size=10,color=navy,bold=False):
    c.setFillColor(color); c.setFont('ZeblineSansBold' if bold else 'ZeblineSans',size);c.drawString(x,y,value)

def arrow(x1,y1,x2,y2,color=teal,dashed=False):
    from math import atan2,cos,sin,pi
    c.setStrokeColor(color);c.setLineWidth(1.4);c.setDash(3,2) if dashed else c.setDash()
    c.line(x1,y1,x2,y2);c.setDash()
    a=atan2(y2-y1,x2-x1);p=c.beginPath();p.moveTo(x2,y2)
    p.lineTo(x2-5*cos(a-pi/6),y2-5*sin(a-pi/6));p.lineTo(x2-5*cos(a+pi/6),y2-5*sin(a+pi/6));p.close()
    c.setFillColor(color);c.drawPath(p,stroke=0,fill=1)

c.setTitle('Zebline ERP-MES-AI Lab: ISA-95 Functional Architecture')
c.setAuthor('Zebline Systems')
c.setFillColor(navy);c.rect(0,H-91,W,91,fill=1,stroke=0)
text(30,H-32,'ZEBLINE  /  ERP-MES-AI INTEGRATION LAB',10,HexColor('#86D9DD'),True)
text(30,H-58,'ISA-95 functional architecture',24,white,True)
text(30,H-77,'PLC-style signals to manufacturing evidence and ERP work-order context',10,HexColor('#D2DEE9'))

rows=[
 ('4','BUSINESS','Planning / logistics','ERPNext','Work orders, item / BOM, target and manufactured quantity',426,blue),
 ('3','OPERATIONS','Manufacturing operations','PostgreSQL MES + traceability','Production evidence | new OPC UA samples | vision inspections',348,teal),
 ('2','CONTROL','Monitoring / acquisition','Virtual PLC + OPC UA source / collector','Modbus path already running; OPC UA addition uses read-only subscriptions',270,blue),
 ('1','SENSING','Sensors / actuators','Simulated signals + DroidCam input','Counter and state signals; real camera frames; no actuator control',192,HexColor('#596C82')),
 ('0','PROCESS','Physical process','Assembly / welding process model','Represented in software; no physical production cell connected',114,HexColor('#596C82'))]
for level,label,role,title,detail,y,color in rows:
    c.setFillColor(light);c.setStrokeColor(border);c.roundRect(30,y,550,64,8,fill=1,stroke=1)
    c.setFillColor(color);c.roundRect(30,y,54,64,8,fill=1,stroke=0)
    text(46,y+29,level,24,white,True)
    text(96,y+45,label,8,color,True);text(96,y+29,role,8.2,muted)
    text(278,y+41,title,11,navy,True)
    # Guard against silent horizontal overflow of detail text.
    if c.stringWidth(detail,'ZeblineSans',8.1)>295:
        # Wrap before painting, so no overflow text remains outside the band.
        words=detail.split();a='';b=''
        for word in words:
            if not b and c.stringWidth((a+' '+word).strip(),'ZeblineSans',8.1)<=292: a=(a+' '+word).strip()
            else: b=(b+' '+word).strip()
        text(278,y+23,a,8.1,muted);text(278,y+11,b,8.1,muted)
    else:
        text(278,y+22,detail,8.1,muted)

# Activity flow, bottom to top. No implication of an actual control command path.
for y in (146,224,302):
    arrow(19,y,19,y+78);c.setStrokeColor(teal);c.line(19,y,28,y);c.line(19,y+78,28,y+78)
arrow(19,380,19,458);c.setStrokeColor(teal);c.line(19,380,28,380);c.line(19,458,28,458)
text(286,335,'L2 -> L3: OPC UA acquisition -> MQTT -> Node-RED -> SQL',8.3,teal,True)
text(282,413,'L3 / L4: work-order context + manufacturing evidence',8.3,blue,True)

c.setFillColor(HexColor('#EAF5F5'));c.roundRect(614,344,198,146,8,fill=1,stroke=0)
text(628,470,'READ-ONLY INVESTIGATION',9,teal,True)
text(628,449,'Existing Claude / FastMCP agents',9)
text(628,431,'New work-order report:',9,navy,True)
text(628,415,'ERPNext GET + MES SELECT',9)
text(628,395,'Match work-order identity;',8.7,muted)
text(628,380,'review counter baselines and gaps.',8.7,muted)
text(628,360,'Human review; no new ERP writes.',8.7,teal,True)
arrow(582,458,611,458,blue,True);arrow(582,380,611,380,teal,True)

text(616,318,'WHAT THE ADDITION PROVES',9,navy,True)
for i,line in enumerate(['Real OPC UA protocol transport','Simulated process signals','Durable captured-event queue','Database acknowledgements','Duplicate keys + explicit gaps']):
    text(618,300-i*16,'- '+line,8.8,muted)
text(616,202,'BOUNDARIES',9,navy,True)
for i,line in enumerate(['MQTT is transport, not a level.','Sample rows are not part counts.','Session counters are cumulative.','ISA-95 mapping is not certification.','OPC UA companion model not used.']):
    text(618,184-i*14,line,8.5,muted)

c.setStrokeColor(border);c.line(30,97,W-30,97)
text(30,80,'IDENTITY',8,teal,True)
text(91,80,'Equipment: cell_id / source_id    |    Operations: work_order    |    Evidence: session_id / sequence / UTC time',9)
text(30,62,'STATUS',8,teal,True)
text(91,62,'OPC UA addition deployed on the running lab; delivery, duplicates and restart recovery verified 12 Dec 2026.',9)
text(30,40,'Functional activity mapping; not a network-zone diagram.  |  12 December 2026',8,muted)
text(30,23,'Sources: ISA-95 series',8,muted)
c.linkURL('https://www.isa.org/standards/isa-95-series-of-standards',(30,20,135,31),relative=0)
text(150,23,'OPC Foundation ISA-95 overview, section 4.2.3',8,muted)
c.linkURL('https://reference.opcfoundation.org/specs/OPC-10030/4.2.3',(150,20,380,31),relative=0)
text(W-88,23,'ZEBLINE  /  01',8,teal,True)
c.showPage();c.save()
print(OUT)
