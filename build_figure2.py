from pathlib import Path
import csv, statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.ticker import FuncFormatter
ROOT=Path(__file__).parent
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.facecolor':'white'})
blue='#17486d'; red='#963d32'; grey='#59636c'; pale='#eef3f6'
def fig(w,h):
 f,a=plt.subplots(figsize=(w,h));a.set(xlim=(0,1),ylim=(0,1));a.axis('off');return f,a
def box(a,x,y,w,h,t,fc=pale,ec=blue,fs=10):
 a.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.008,rounding_size=0.012',fc=fc,ec=ec,lw=1.2));a.text(x+w/2,y+h/2,t,ha='center',va='center',fontsize=fs,color='#162a39')
def arrow(a,p,q,t=None,c=blue,rad=0):
 a.add_patch(FancyArrowPatch(p,q,arrowstyle='-|>',mutation_scale=12,lw=1.25,color=c,connectionstyle=f'arc3,rad={rad}'))
 if t:a.text((p[0]+q[0])/2,(p[1]+q[1])/2+0.026,t,ha='center',va='bottom',fontsize=9,color=c)
def save(f,name):
 f.savefig(ROOT/'assets'/name,dpi=330,bbox_inches='tight',pad_inches=.08);plt.close(f)
f,a=fig(6.65,3.55)
for y in [.76,.46,.16]:
 box(a,.015,y,.19,.15,'Власна\nмітка',fs=10)
 box(a,.79,y,.195,.15,'Навчальна\nціль',fs=10)
for y,t in [(.76,'Розбиття'),(.46,'Відбір\nпараметра'),(.16,'Конструювання\nцілі / пулу')]:
 box(a,.37,y,.28,.15,t,fs=10);arrow(a,(.205,y+.075),(.37,y+.075));arrow(a,(.65,y+.075),(.79,y+.075))
a.plot([.72,.72],[.74,.94],color=red,lw=2.1);a.text(.715,.985,'Відсікання ①',ha='center',fontsize=9,color=red)
a.plot([.72,.72],[.44,.64],color=red,lw=2.1);a.text(.715,.67,'Відсікання ②',ha='center',fontsize=9,color=red)
a.text(.5,.015,'Широкий режим: без ① і ②  •  фіксовані розбиття: ①\nФіксовані розбиття й відбір: ① + ②; прямий шлях залишається',ha='center',va='bottom',fontsize=9)
save(f,'fig2_views.png')
