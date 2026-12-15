"""Only the rack diodes can change in the stable background."""
import numpy as np
def check_framing(a,b):
 y,x=np.nonzero(np.any(a!=b,axis=2))
 assert len(y)<=12
 assert np.all((x>=46)&(x<=66)&(y>=91)&(y<=96))
 for im in (a,b):
  rgb=im[y,x]
  assert np.all((rgb==0).all(axis=1)|(rgb==[219,255,219]).all(axis=1))
