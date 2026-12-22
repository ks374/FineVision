"""猴子亮暗选择模拟器。运行 python monkey_simulator.py --low 30 --high 70 --n 1000"""
import argparse
import numpy as np
from scipy.optimize import minimize

# 由用户提供的热图人工录入。数字是选择较亮点的正确率 (%)，不是原始试次数。
OBSERVATIONS = {
 10:{20:46,30:43,40:100,50:71,60:100,70:100,80:93,90:87},
 20:{30:82,40:63,50:68,60:81,70:89,80:81,90:82},
 30:{40:62,50:65,60:36,70:73,80:67,90:78},
 40:{50:40,60:55,70:63,80:60,90:30},
 50:{60:87,70:80,80:40,90:61},
 60:{70:69,80:40,90:53},
 70:{80:53,90:50},
 80:{90:45},
}

class MonkeySimulator:
    """根据热图拟合带位置/亮度依赖的平滑心理物理曲线。

    对应每对 (low,high) 的 p_correct；异常小于50%的观察值作为噪声保留在残差中，
    最终模型限定 p_correct>=0.5，避免把有限样本波动当作稳定的反向辨别。
    """
    def __init__(self, seed=2026, smooth=17.0, prior_strength=2.5, model_mode="fitted"):
        self.rng=np.random.default_rng(seed)
        self.smooth=float(smooth)
        self.prior_strength=float(prior_strength)
        if model_mode not in ("fitted", "pair"):
            raise ValueError("model_mode must be fitted or pair")
        self.model_mode=model_mode
        xy=[]; y=[]
        for low, row in OBSERVATIONS.items():
            for high, pct in row.items():
                xy.append((low,high)); y.append(pct/100)
        self.xy=np.array(xy,float)
        self.y=np.array(y,float)
        d=self.xy[:,1]-self.xy[:,0]
        # 受约束、低自由度的基线：差值越大，平均辨别率越高。
        def loss(z):
            scale=np.exp(z[0]); ceiling=0.5+0.49/(1+np.exp(-z[1]))
            pred=0.5+(ceiling-0.5)*(1-np.exp(-d/scale))
            return np.sum((pred-self.y)**2)
        fit=minimize(loss,[np.log(28),1.0],method='Nelder-Mead')
        self.scale=float(np.exp(fit.x[0])); self.ceiling=float(0.5+0.49/(1+np.exp(-fit.x[1])))
        self.residual=self.y-self._baseline(d)

    def _baseline(self,d):
        return 0.5+(self.ceiling-0.5)*(-np.expm1(-np.asarray(d)/self.scale))

    def accuracy(self, low, high):
        low,high=np.broadcast_arrays(np.asarray(low,float),np.asarray(high,float))
        d=np.abs(high-low)
        mid=(low+high)/2
        # 在差值-中点二维空间对历史数据做局部平滑，并向基线收缩。
        od=self.xy[:,1]-self.xy[:,0]
        om=self.xy.mean(axis=1)
        weights=np.exp(-0.5*((d[...,None]-od)/self.smooth)**2-0.5*((mid[...,None]-om)/self.smooth)**2)
        correction=np.sum(weights*self.residual,axis=-1)/(np.sum(weights,axis=-1)+self.prior_strength)
        # 接近相等时必定趋向机会水平。
        pred=self._baseline(d)+correction*(1-np.exp(-d/7))
        if self.model_mode == "pair":
            # 历史点对概率图：对观测点对采用距离加权插值；未测组合用拟合基线回退。
            # 当前缺少各组合试次数，因此不能把观察百分比当作无误差的真值。
            distance2=((low[...,None]-self.xy[:,0])/self.smooth)**2 + ((high[...,None]-self.xy[:,1])/self.smooth)**2
            w=np.exp(-0.5*distance2)
            observed=np.sum(w*self.y,axis=-1)/(np.sum(w,axis=-1)+1e-12)
            reliability=np.sum(w,axis=-1)/(np.sum(w,axis=-1)+self.prior_strength)
            pred=reliability*observed+(1-reliability)*self._baseline(d)
            pred=0.5+(pred-0.5)*(1-np.exp(-d/7))
        return np.where(d<1e-9,0.5,np.clip(pred,0.5,0.98))

    def p_choose_hidden(self, hidden, reference):
        hidden=np.asarray(hidden,float); reference=np.asarray(reference,float)
        acc=self.accuracy(np.minimum(hidden,reference),np.maximum(hidden,reference))
        return np.where(hidden>reference,acc,np.where(hidden<reference,1-acc,0.5))

    def choose(self, hidden, reference, hidden_on_left=True):
        """返回 'left'/'right'，仅本函数知道 hidden 真实值。"""
        p=float(self.p_choose_hidden(hidden,reference))
        chooses_hidden=bool(self.rng.random()<p)
        return 'left' if chooses_hidden==bool(hidden_on_left) else 'right'

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--low',type=int,default=30)
    ap.add_argument('--high',type=int,default=70)
    ap.add_argument('--n',type=int,default=1000)
    ap.add_argument('--seed',type=int,default=2026)
    args=ap.parse_args()
    sim=MonkeySimulator(seed=args.seed)
    results=[sim.choose(args.high,args.low)=='left' for _ in range(args.n)]
    print(f'亮度 {args.low} vs {args.high} | 模型正确率={float(sim.accuracy(args.low,args.high)):.1%} | 模拟正确率={np.mean(results):.1%} ({args.n}次)')
