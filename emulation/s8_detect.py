"""Recognise production panels from full-width rules, no test markers."""
from studio_check import rgb

GOLD = bytes((213,182,0))

def dashboard(f):
    if rgb(f,27,33)==rgb(f,28,438)==GOLD:
        return "classic"
    def rule(y, minimum):
        c=rgb(f,25,y)
        return min(c)>minimum and all(rgb(f,x,y)==c for x in (114,266,500,698))
    if rule(53,45) and rule(407,45) and min(rgb(f,87,379))>175:
        return "A"
    if rule(52,128) and rule(384,128) and min(rgb(f,269,133))>40:
        return "C"
    if rule(49,105) and min(rgb(f,87,379))>105 and rgb(f,20,310)[2]>rgb(f,20,310)[0]+12:
        return "E"
    return None

def home_accent(f):
    return GOLD if dashboard(f) else bytes(3)
