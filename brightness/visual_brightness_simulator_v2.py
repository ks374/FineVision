"""Mac/Windows 本地可视化：亮暗点呈现、猴子选择、贝叶斯更新、六次参考点轨迹。
依赖 numpy scipy pandas matplotlib tkinter；同目录放 monkey_simulator.py / adaptive_brightness_experiment.py
运行 python3 visual_brightness_simulator_v2.py
"""
import csv
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from monkey_simulator import MonkeySimulator
from adaptive_brightness_experiment import AdaptiveEstimator

MAX_TRIALS = 6
TOLERANCE = 10

class VisualApp:
    def __init__(self, root):
        self.root = root
        root.title('猴子亮度判断 · 自适应参考点轨迹 V2')
        root.geometry('1380x920')
        root.minsize(1060,720)
        self.rng = np.random.default_rng()
        self.mode = tk.StringVar(value='pair')
        self.reveal = tk.BooleanVar(value=False)
        self.speed = tk.IntVar(value=1200)
        self.running = False
        self.pending = None
        self.rows = []
        self.trial = 0
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill='x')
        ttk.Label(bar,text='历史点对模型').pack(side='left')
        self.mode_box = ttk.Combobox(bar,textvariable=self.mode,values=['pair','fitted'],state='readonly',width=9)
        self.mode_box.pack(side='left',padx=5)
        self.mode_box.bind('<<ComboboxSelected>>',lambda e:self.reset())
        ttk.Button(bar,text='新建隐藏亮度',command=self.reset).pack(side='left',padx=3)
        self.next_btn = ttk.Button(bar,text='呈现下一参考点',command=self.next_action)
        self.next_btn.pack(side='left',padx=3)
        self.auto_btn = ttk.Button(bar,text='自动播放',command=self.toggle_auto)
        self.auto_btn.pack(side='left',padx=3)
        ttk.Checkbutton(bar,text='显示真实亮度（仅调试）',variable=self.reveal,command=self.render).pack(side='left',padx=6)
        ttk.Button(bar,text='导出逐试次CSV',command=self.export).pack(side='left',padx=3)
        ttk.Label(bar,text='间隔ms').pack(side='left',padx=(10,2))
        ttk.Spinbox(bar,from_=300,to=5000,increment=100,textvariable=self.speed,width=6).pack(side='left')
        self.info = tk.StringVar()
        ttk.Label(root,textvariable=self.info,padding=(12,3)).pack(anchor='w')
        pane = ttk.Panedwindow(root,orient='horizontal')
        pane.pack(fill='both',expand=True,padx=10,pady=6)
        left = ttk.Frame(pane)
        right = ttk.Frame(pane)
        pane.add(left,weight=3)
        pane.add(right,weight=4)
        self.stage = tk.Canvas(left,bg='#101010',height=285,highlightthickness=0)
        self.stage.pack(fill='x')
        self.stage.bind('<Configure>',lambda e:self.render_stage())
        self.selection = tk.StringVar()
        ttk.Label(left,textvariable=self.selection,wraplength=480,padding=(3,8),font=('Arial',11)).pack(anchor='w')
        ttk.Label(left,text='本轮逐试次记录（每行一个参考点，而非最终估计散点）').pack(anchor='w',pady=(4,3))
        cols=('n','r','position','response','estimate','mass','gain')
        self.tree = ttk.Treeview(left,columns=cols,show='headings',height=12)
        specs=[('n','Trial',48),('r','参考R',58),('position','隐藏点位置',84),('response','猴子选择',85),('estimate','估计T',60),('mass','±10后验',82),('gain','信息增益',75)]
        for key,label,width in specs:
            self.tree.heading(key,text=label)
            self.tree.column(key,width=width,anchor='center')
        self.tree.pack(fill='both',expand=True)
        self.fig = Figure(figsize=(7.2,8),dpi=95)
        self.ax_post = self.fig.add_subplot(311)
        self.ax_gain = self.fig.add_subplot(312)
        self.ax_trace = self.fig.add_subplot(313)
        self.fig.subplots_adjust(hspace=.72,left=.12,right=.96,top=.95,bottom=.09)
        self.plot = FigureCanvasTkAgg(self.fig,master=right)
        self.plot.get_tk_widget().pack(fill='both',expand=True)
        ttk.Label(root,text='流程：先呈现两点 → 模拟猴子选择 → 更新后验 → 选择下一参考点；最多6次，成功标准为误差±10。历史数据为热图百分比，尚无各点对原始试次数。',padding=(10,5)).pack(anchor='w')
        self.reset()

    def reset(self):
        self.running = False
        self.auto_btn.configure(text='自动播放')
        self.monkey = MonkeySimulator(seed=int(self.rng.integers(0,2**31)),model_mode=self.mode.get())
        self.observer = MonkeySimulator(seed=int(self.rng.integers(0,2**31)),model_mode=self.mode.get())
        self.est = AdaptiveEstimator(self.observer)
        self.hidden = int(self.rng.integers(10,91))
        self.rows = []
        self.trial = 0
        self.pending = None
        self.chosen = None
        for item in self.tree.get_children():self.tree.delete(item)
        self.selection.set('准备就绪：点击「呈现下一参考点」，观察两个亮暗点。')
        self.next_btn.configure(text='呈现下一参考点')
        self.render()

    def next_action(self):
        if self.trial >= MAX_TRIALS and self.pending is None:
            return
        if self.pending is None:
            reference, gain = self.est.next_reference()
            hidden_left = bool(self.rng.integers(0,2))
            self.pending = (reference,gain,hidden_left)
            self.chosen = None
            self.selection.set(f'第 {self.trial+1} 次：参考亮度 R={reference} 已呈现；点击「模拟猴子选择」。')
            self.next_btn.configure(text='模拟猴子选择')
        else:
            reference,gain,hidden_left = self.pending
            response = self.monkey.choose(self.hidden,reference,hidden_on_left=hidden_left)
            chose_hidden = (response=='left')==hidden_left
            self.est.update(reference,chose_hidden)
            estimate,mass = self.est.estimate(TOLERANCE)
            self.trial += 1
            self.chosen = response
            record=dict(trial=self.trial,reference=reference,hidden_left=hidden_left,
                        chosen_side=response,chosen_hidden=chose_hidden,estimated=estimate,
                        posterior_mass=mass,information_gain_bits=gain,true_hidden=self.hidden,
                        absolute_error=abs(estimate-self.hidden))
            self.rows.append(record)
            self.tree.insert('','end',values=(self.trial,reference,'左' if hidden_left else '右',
                         '隐藏点' if chose_hidden else '参考点',estimate,f'{mass:.1%}',f'{gain:.3f}'))
            self.selection.set(f'第 {self.trial} 次：猴子选择{"左" if response=="left" else "右"}侧（{"隐藏点" if chose_hidden else "参考点"}）。当前估计 {estimate}。')
            self.pending = None
            if self.trial >= MAX_TRIALS:
                self.selection.set(self.selection.get()+f' 最终误差 {abs(estimate-self.hidden)}；±{TOLERANCE} {"成功" if abs(estimate-self.hidden)<=TOLERANCE else "失败"}。')
                self.running = False
                self.auto_btn.configure(text='自动播放')
                self.next_btn.configure(text='本轮已完成')
            else:
                self.next_btn.configure(text='呈现下一参考点')
        self.render()

    def toggle_auto(self):
        if self.running:
            self.running=False
            self.auto_btn.configure(text='自动播放')
            return
        if self.trial >= MAX_TRIALS and self.pending is None:self.reset()
        self.running=True
        self.auto_btn.configure(text='暂停播放')
        self.auto_tick()

    def auto_tick(self):
        if not self.running:return
        self.next_action()
        if self.running:self.root.after(max(300,int(self.speed.get())),self.auto_tick)

    def render_stage(self):
        c=self.stage
        c.delete('all')
        w=max(c.winfo_width(),400)
        h=max(c.winfo_height(),260)
        c.create_text(w/2,25,text=f'Trial {min(self.trial+1,MAX_TRIALS)} / {MAX_TRIALS}  ·  选择较亮的点',fill='#eee',font=('Arial',14))
        if self.pending is not None:
            ref,_,hidden_left=self.pending
        elif self.rows:
            ref=self.rows[-1]['reference']
            hidden_left=self.rows[-1]['hidden_left']
        else:
            c.create_text(w/2,h/2,text='等待呈现参考点',fill='#bbb',font=('Arial',16))
            return
        vals=(self.hidden,ref) if hidden_left else (ref,self.hidden)
        for i,val in enumerate(vals):
            x=w*(.28 if i==0 else .72)
            y=h*.51
            radius=min(35,w*.065)
            col=f'#{val:02x}{val:02x}{val:02x}'
            c.create_oval(x-radius,y-radius,x+radius,y+radius,fill=col,outline='#777')
            c.create_text(x,y+radius+23,text='左侧' if i==0 else '右侧',fill='#ccc')
            if self.pending is None and self.chosen==('left' if i==0 else 'right'):
                c.create_oval(x-radius-9,y-radius-9,x+radius+9,y+radius+9,outline='#55d99b',width=3)
                c.create_text(x,y-radius-23,text='猴子选择',fill='#55d99b')
        c.create_text(w/2,h-17,text='显示亮度：RGB=(L,L,L)；黑色背景',fill='#888')

    def render(self):
        estimate,mass=self.est.estimate(TOLERANCE)
        true_text=f'真实亮度 T={self.hidden}（调试）' if self.reveal.get() else '真实亮度 T：隐藏'
        self.info.set(f'{true_text}  |  已完成 {self.trial}/{MAX_TRIALS} 次  |  当前估计 {estimate}  |  ±{TOLERANCE} 后验概率 {mass:.1%}  |  模型 {self.mode.get()}')
        self.render_stage()
        grid=self.est.grid
        self.ax_post.clear()
        self.ax_post.plot(grid,self.est.posterior,color='#3269b3',lw=2)
        self.ax_post.axvline(estimate,color='#e58a24',ls='--',label=f'estimate {estimate}')
        if self.reveal.get():self.ax_post.axvline(self.hidden,color='#ae4e98',ls=':',label=f'true {self.hidden}')
        self.ax_post.set(title='Posterior: hidden brightness',xlabel='Hidden brightness T',ylabel='Probability',xlim=(10,90))
        self.ax_post.legend(fontsize=8,loc='upper right')
        prior=self.est.posterior[:,None]
        like=self.est.likelihood
        def entropy(p):
            p=np.clip(p,1e-12,1-1e-12)
            return -p*np.log2(p)-(1-p)*np.log2(1-p)
        gain=entropy(np.sum(prior*like,axis=0))-np.sum(prior*entropy(like),axis=0)
        proposed,_=self.est.next_reference()
        self.ax_gain.clear()
        self.ax_gain.plot(self.est.references,gain,color='#23886d',lw=2)
        self.ax_gain.axvline(proposed,color='#e58a24',ls='--',label=f'next R={proposed}')
        self.ax_gain.set(title='Expected information gain: candidate references',xlabel='Reference brightness R',ylabel='Information gain (bits)',xlim=(10,90))
        self.ax_gain.legend(fontsize=8,loc='upper right')
        self.ax_trace.clear()
        if self.rows:
            xs=[r['trial'] for r in self.rows]
            refs=[r['reference'] for r in self.rows]
            estimates=[r['estimated'] for r in self.rows]
            self.ax_trace.plot(xs,refs,'o-',color='#2b76b9',label='Reference R')
            self.ax_trace.plot(xs,estimates,'s--',color='#d18b28',label='Posterior estimate')
            for x,r in zip(xs,self.rows):
                mark='H' if r['chosen_hidden'] else 'R'
                self.ax_trace.annotate(mark,(x,r['reference']),xytext=(0,8),textcoords='offset points',ha='center',fontsize=8)
        if self.reveal.get():self.ax_trace.axhline(self.hidden,color='#a64d91',ls=':',label='True hidden')
        self.ax_trace.set(title='Within-run trajectory (H=choose hidden, R=choose reference)',xlabel='Trial',ylabel='Brightness',xlim=(.7,6.3),ylim=(8,94),xticks=range(1,7))
        self.ax_trace.legend(loc='upper right',fontsize=8)
        self.plot.draw_idle()

    def export(self):
        if not self.rows:
            messagebox.showinfo('提示','请先进行至少一次判断')
            return
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='visual_trial_log.csv',filetypes=[('CSV','*.csv')])
        if not path:return
        with open(path,'w',newline='',encoding='utf-8-sig') as f:
            writer=csv.DictWriter(f,fieldnames=list(self.rows[0]))
            writer.writeheader()
            writer.writerows(self.rows)
        messagebox.showinfo('已保存',path)

if __name__=='__main__':
    root=tk.Tk()
    VisualApp(root)
    root.mainloop()
