"""交互式亮度判断可视化。与 monkey_simulator.py / adaptive_brightness_experiment.py 同目录。
运行: python visual_brightness_simulator.py
"""
import csv
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from monkey_simulator import MonkeySimulator
from adaptive_brightness_experiment import AdaptiveEstimator

class VisualApp:
    def __init__(self, root):
        self.root=root; root.title('猴子亮度判断 · 贝叶斯自适应可视化'); root.geometry('1250x830'); root.minsize(950,650)
        self.rng=np.random.default_rng(); self.mode=tk.StringVar(value='pair'); self.reveal=tk.BooleanVar(value=False)
        self.speed=tk.IntVar(value=1100); self.running=False; self.rows=[]; self.trial=0
        bar=ttk.Frame(root,padding=8);bar.pack(fill='x')
        ttk.Label(bar,text='历史判断模型').pack(side='left')
        ttk.Combobox(bar,textvariable=self.mode,values=['pair','fitted'],state='readonly',width=10).pack(side='left',padx=6)
        ttk.Button(bar,text='新建隐藏亮度',command=self.reset).pack(side='left',padx=4)
        ttk.Button(bar,text='下一次判断',command=self.step).pack(side='left',padx=4)
        self.autob=ttk.Button(bar,text='自动播放',command=self.toggle_auto);self.autob.pack(side='left',padx=4)
        ttk.Checkbutton(bar,text='显示真实亮度（调试）',variable=self.reveal,command=self.render).pack(side='left',padx=8)
        ttk.Button(bar,text='导出本轮CSV',command=self.export).pack(side='left',padx=4)
        ttk.Label(bar,text='间隔 ms').pack(side='left',padx=(12,2))
        ttk.Spinbox(bar,from_=300,to=5000,increment=100,textvariable=self.speed,width=6).pack(side='left')
        self.info=tk.StringVar();ttk.Label(root,textvariable=self.info,padding=(12,0),font=('Arial',11)).pack(anchor='w')
        main=ttk.Panedwindow(root,orient='horizontal');main.pack(fill='both',expand=True,padx=10,pady=8)
        left=ttk.Frame(main);right=ttk.Frame(main);main.add(left,weight=3);main.add(right,weight=4)
        self.stage=tk.Canvas(left,bg='#141414',height=310,highlightthickness=0);self.stage.pack(fill='x')
        self.stage.bind('<Configure>',lambda e:self.render_stage())
        self.selection=tk.StringVar(value='等待开始');ttk.Label(left,textvariable=self.selection,font=('Arial',12),padding=10).pack(anchor='w')
        ttk.Label(left,text='本轮历史（猴子选择的亮点 / 参考点）').pack(anchor='w',pady=(12,4))
        self.tree=ttk.Treeview(left,columns=('n','r','side','pick','est','mass','ig'),show='headings',height=11)
        for k,label,w in [('n','次数',45),('r','参考R',60),('side','隐藏点位置',90),('pick','选择',100),('est','估计T',65),('mass','±10后验概率',105),('ig','信息增益',90)]:
            self.tree.heading(k,text=label);self.tree.column(k,width=w,anchor='center')
        self.tree.pack(fill='both',expand=True)
        self.fig=Figure(figsize=(7,6),dpi=95);self.ax1=self.fig.add_subplot(211);self.ax2=self.fig.add_subplot(212)
        self.fig.subplots_adjust(hspace=.55,left=.10,right=.97,top=.94,bottom=.10)
        self.plot=FigureCanvasTkAgg(self.fig,master=right);self.plot.get_tk_widget().pack(fill='both',expand=True)
        ttk.Label(root,text='说明：历史点对正确率用于猴子模拟和估计器的选择似然；真实亮度仅模拟器知道。灰度值10–90在黑色背景上视觉差异较小。',padding=(12,3)).pack(anchor='w')
        self.reset()

    def reset(self):
        self.running=False
        if hasattr(self,'autob'):self.autob.configure(text='自动播放')
        self.monkey=MonkeySimulator(seed=int(self.rng.integers(0,2**31)),model_mode=self.mode.get())
        self.model=MonkeySimulator(seed=int(self.rng.integers(0,2**31)),model_mode=self.mode.get())
        self.est=AdaptiveEstimator(self.model)
        self.hidden=int(self.rng.integers(10,91));self.trial=0;self.rows=[];self.display_ref=None;self.hidden_left=True;self.chosen=None
        for x in self.tree.get_children():self.tree.delete(x)
        self.selection.set('准备就绪：点击「下一次判断」，开始第 1 次比较。')
        self.render()

    def step(self):
        if self.trial>=6:
            self.running=False;self.autob.configure(text='自动播放');return
        r,ig=self.est.next_reference();self.hidden_left=bool(self.rng.integers(0,2))
        response=self.monkey.choose(self.hidden,r,hidden_on_left=self.hidden_left)
        choose_hidden=(response=='left')==self.hidden_left
        self.est.update(r,choose_hidden);estimate,mass=self.est.estimate(10)
        self.trial+=1;self.display_ref=r;self.chosen=response
        record=dict(trial=self.trial,reference=r,hidden_left=self.hidden_left,chosen_side=response,chosen_hidden=choose_hidden,estimated=estimate,posterior_mass=mass,information_gain_bits=ig,true_hidden=self.hidden)
        self.rows.append(record)
        self.tree.insert('','end',values=(self.trial,r,'左' if self.hidden_left else '右','隐藏点' if choose_hidden else '参考点',estimate,f'{mass:.1%}',f'{ig:.3f}'))
        self.selection.set(f'第 {self.trial} 次：模拟猴子选择了 {"左" if response=="left" else "右"}侧（{"隐藏点" if choose_hidden else "参考点"}）。')
        if self.trial==6:
            self.selection.set(self.selection.get()+f'  最终估计 {estimate}；误差 {estimate-self.hidden:+d}；±10 {"成功" if abs(estimate-self.hidden)<=10 else "失败"}。')
            self.running=False;self.autob.configure(text='自动播放')
        self.render()

    def toggle_auto(self):
        if self.running:
            self.running=False;self.autob.configure(text='自动播放');return
        if self.trial==6:self.reset()
        self.running=True;self.autob.configure(text='暂停播放');self.auto_tick()

    def auto_tick(self):
        if not self.running:return
        self.step()
        if self.running:self.root.after(max(300,int(self.speed.get())),self.auto_tick)

    def render_stage(self):
        c=self.stage;c.delete('all');w=max(c.winfo_width(),450);h=max(c.winfo_height(),280)
        c.create_text(w/2,25,text=f'Trial {self.trial} / 6    ·    请选择较亮的点',fill='#e7e7e7',font=('Arial',15))
        if self.display_ref is None:
            c.create_text(w/2,h/2,text='等待第 1 次判断',fill='#bcbcbc',font=('Arial',17));return
        vals=(self.hidden,self.display_ref) if self.hidden_left else (self.display_ref,self.hidden)
        for i,v in enumerate(vals):
            x=w*(.28 if i==0 else .72);y=h*.52;rad=min(35,w*.065)
            col=f'#{v:02x}{v:02x}{v:02x}'
            c.create_oval(x-rad,y-rad,x+rad,y+rad,fill=col,outline='#777',width=1)
            c.create_text(x,y+rad+23,text='左侧' if i==0 else '右侧',fill='#c9c9c9')
            if self.chosen==('left' if i==0 else 'right'):
                c.create_oval(x-rad-9,y-rad-9,x+rad+9,y+rad+9,outline='#49d18b',width=3)
                c.create_text(x,y-rad-25,text='猴子选择',fill='#49d18b',font=('Arial',11,'bold'))
        c.create_text(w/2,h-20,text='灰度显示采用 RGB=(亮度,亮度,亮度)',fill='#888')

    def render(self):
        estimate,mass=self.est.estimate(10)
        truth=f'真实隐藏亮度：{self.hidden}' if self.reveal.get() else '真实隐藏亮度：保密（估计算法不可访问）'
        self.info.set(f'{truth}     当前估计：{estimate}     ±10 后验概率：{mass:.1%}     模型：{self.mode.get()}')
        self.render_stage()
        grid=self.est.grid;self.ax1.clear();self.ax1.plot(grid,self.est.posterior,color='#336ec5',lw=2)
        self.ax1.axvline(estimate,color='#e18d25',ls='--',label=f'estimate={estimate}')
        if self.reveal.get():self.ax1.axvline(self.hidden,color='#b24f9b',ls=':',label=f'true={self.hidden}')
        self.ax1.set(title='Posterior distribution of hidden brightness',xlabel='Hidden brightness T',ylabel='Probability',xlim=(10,90));self.ax1.legend(loc='upper right',fontsize=8)
        # Information gain for each candidate reference, based only on posterior and historical choice model.
        prior=self.est.posterior[:,None];like=self.est.likelihood;eps=1e-12
        def ent(p):
            p=np.clip(p,eps,1-eps);return -p*np.log2(p)-(1-p)*np.log2(1-p)
        gains=ent(np.sum(prior*like,axis=0))-np.sum(prior*ent(like),axis=0)
        next_r=int(self.est.references[np.argmax(gains)])
        self.ax2.clear();self.ax2.plot(self.est.references,gains,color='#258b70',lw=2)
        self.ax2.axvline(next_r,color='#d97725',ls='--',label=f'candidate R={next_r}')
        self.ax2.set(title='Expected information gain of next reference',xlabel='Reference brightness R',ylabel='Information gain (bits)',xlim=(10,90));self.ax2.legend(loc='upper right',fontsize=8)
        self.plot.draw_idle()

    def export(self):
        if not self.rows:messagebox.showinfo('提示','请先进行至少一次判断');return
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='visual_trial_log.csv',filetypes=[('CSV','*.csv')]);
        if not path:return
        with open(path,'w',newline='',encoding='utf-8-sig') as f:
            writer=csv.DictWriter(f,fieldnames=list(self.rows[0]));writer.writeheader();writer.writerows(self.rows)
        messagebox.showinfo('已保存',path)

if __name__=='__main__':
    root=tk.Tk();VisualApp(root);root.mainloop()
