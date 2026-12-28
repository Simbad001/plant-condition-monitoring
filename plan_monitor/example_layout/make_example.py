from reportlab.pdfgen import canvas
import ezdxf
rooms=[("Filling hall",40,300,360,230,[("P-201 Feed pump",90,460),("B-201",200,460),("W-201",310,460),("TK-201",120,370)]),("Compressor room",430,300,370,230,[("K-201A",500,450),("K-201B",640,450),("M-204",570,360)]),("Pump room",40,50,360,220,[("P-202A",110,170),("P-202B",250,170),("E-201 Cooler",180,95)]),("Packing",430,50,370,220,[("Z-301",500,170),("GB-201",640,170),("TR-201",570,95)])]
c=canvas.Canvas("layout.pdf",pagesize=(842,595));c.setTitle("Example layout")
for n,x,y,w,h,ms in rooms:
    c.setLineWidth(3);c.rect(x,y,w,h);c.setFont("Helvetica-Bold",12);c.drawString(x+10,y+h-18,n)
    for t,a,b in ms:
        c.setLineWidth(1);c.rect(a-24,b-16,48,32);c.setFont("Helvetica",8);c.drawCentredString(a,b-3,t)
c.setFont("Helvetica",9);c.drawString(40,25,"Example plant layout   Scale 1:100   Drawing A-1001   Rev 02");c.showPage();c.drawString(100,300,"P-901 second page");c.showPage();c.save()
d=ezdxf.new(units=4);m=d.modelspace();b=d.blocks.new("PUMP");b.add_circle((0,0),300);b.add_line((-300,0),(300,0))
for n,x,y,w,h,ms in rooms:
    k=30;m.add_lwpolyline([(x*k,y*k),((x+w)*k,y*k),((x+w)*k,(y+h)*k),(x*k,(y+h)*k)],close=True);m.add_mtext(n,dxfattribs=dict(insert=(x*k+300,(y+h)*k-200),char_height=300))
    for t,a,q in ms:
        m.add_blockref("PUMP",(a*k,q*k));m.add_text(t,height=220).set_placement((a*k,q*k-700),align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
m.add_arc((12000,8000),800,0,90);d.saveas("layout.dxf")
