from PIL import Image,ImageDraw
s=8
im=Image.new("RGBA",(s*64,s*64))
p=ImageDraw.Draw(im)
def rect(*a):return tuple(q*s for q in a)
p.rounded_rectangle(rect(0,0,64,64),radius=15*s,fill="#0b605a")
p.ellipse(rect(12,12,52,52),outline="white",width=3*s)
p.ellipse(rect(23,13,41,51),outline="white",width=2*s)
p.ellipse(rect(5,24,59,40),outline="#a1edcb",width=3*s)
p.ellipse(rect(44,11,55,22),fill="#ff9e67")
im.save("panorama.ico",sizes=[(a,a) for a in (16,24,32,48,64,128,256)])
