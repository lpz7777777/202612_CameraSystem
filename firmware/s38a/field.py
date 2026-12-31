from pathlib import Path
import sys,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'s38'))
import field as camera
if __name__=='__main__':
    p=argparse.ArgumentParser(description=camera.__doc__)
    p.add_argument('action',choices=['start','read'])
    camera.BUILD='S38.1'
    camera.run(p.parse_args().action=='start')
