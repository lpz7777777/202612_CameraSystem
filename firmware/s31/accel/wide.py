"""Full width fast paths, negative channel detail and 10 film signatures."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[3]
p=root/'firmware/s28/accel/films.py'
a=p.read_text().replace("w,h=319,121","w,h=5184,107").replace("('s27','s28')","('orig','s28')").replace("319 x 121 odd edges","5184 x 107 wide")
exec(compile(a,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
