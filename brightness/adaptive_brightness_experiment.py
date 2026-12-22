"""最多6次选择的隐藏亮度贝叶斯自适应估计。

运行: python adaptive_brightness_experiment.py --runs 1000 --max-trials 6 --tolerance 10
依赖: numpy scipy pandas matplotlib；需与 monkey_simulator.py 放在同一目录。
"""
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from monkey_simulator import MonkeySimulator

class AdaptiveEstimator:
    """只看选择结果，不接触真实 hidden。"""
    def __init__(self, observer_model, grid=None, references=None):
        self.grid=np.arange(10,91) if grid is None else np.asarray(grid)
        self.references=np.arange(10,91) if references is None else np.asarray(references)
        self.posterior=np.ones(len(self.grid))/len(self.grid)
        # 第 i 行为候选隐藏亮度，第 j 列为参考亮度。
        self.likelihood=np.asarray(observer_model.p_choose_hidden(self.grid[:,None],self.references[None,:]))
        self.history=[]

    def next_reference(self):
        """最大化下一次回答的预期信息增益。"""
        prior=self.posterior[:,None]
        prob_left=np.sum(prior*self.likelihood,axis=0)
        eps=1e-12
        h=lambda p: -(np.clip(p,eps,1-eps)*np.log2(np.clip(p,eps,1-eps))+(1-np.clip(p,eps,1-eps))*np.log2(1-np.clip(p,eps,1-eps)))
        # I(T;response|R)=H(response|R)-E_T H(response|T,R)
        gain=h(prob_left)-np.sum(prior*h(self.likelihood),axis=0)
        # 稳定选择：相同信息量时取接近后验中位数的参考点。
        median=self.grid[np.searchsorted(np.cumsum(self.posterior),0.5)]
        score=gain-1e-9*np.abs(self.references-median)
        return int(self.references[np.argmax(score)]),float(np.max(gain))

    def update(self, reference, chose_hidden):
        j=int(np.where(self.references==reference)[0][0])
        like=self.likelihood[:,j] if chose_hidden else 1-self.likelihood[:,j]
        self.posterior*=np.maximum(like,1e-12)
        self.posterior/=self.posterior.sum()
        self.history.append((reference,bool(chose_hidden)))

    def estimate(self, tolerance=10):
        # 选择使±tolerance内后验概率最大的整数，而非偷窥真实值。
        mask=(np.abs(self.grid[:,None]-self.grid[None,:])<=tolerance)
        mass=np.sum(self.posterior[:,None]*mask,axis=0)
        idx=int(np.argmax(mass))
        return int(self.grid[idx]),float(mass[idx])

def run(args):
    simulator=MonkeySimulator(seed=args.seed,smooth=args.smooth,prior_strength=args.prior_strength,model_mode=args.model_mode)
    # 估计器只得到独立拟合的观察模型，绝不读取 simulator 的隐藏亮度。
    model=MonkeySimulator(seed=args.seed+1,smooth=args.smooth,prior_strength=args.prior_strength,model_mode=args.model_mode)
    rng=np.random.default_rng(args.seed+2)
    rows=[]; steps=[]
    for run_id in range(1,args.runs+1):
        true=int(rng.integers(10,91))
        estimator=AdaptiveEstimator(model)
        for trial in range(1,args.max_trials+1):
            ref,info=estimator.next_reference()
            hidden_left=bool(rng.integers(0,2))
            response=simulator.choose(true,ref,hidden_on_left=hidden_left)
            chose_hidden=(response=='left')==hidden_left
            estimator.update(ref,chose_hidden)
            estimate,confidence=estimator.estimate(args.tolerance)
            steps.append(dict(run=run_id,trial=trial,reference=ref,hidden_on_left=hidden_left,
                              response=response,chose_hidden=chose_hidden,estimate=estimate,
                              posterior_probability=confidence,information_gain_bits=info,
                              true_brightness=true))
            if args.stop_confidence>0 and confidence>=args.stop_confidence:
                break
        estimate,confidence=estimator.estimate(args.tolerance)
        rows.append(dict(run=run_id,true_brightness=true,estimated_brightness=estimate,
                         trials=len(estimator.history),error=estimate-true,
                         absolute_error=abs(estimate-true),success=int(abs(estimate-true)<=args.tolerance),
                         posterior_probability=confidence))
    df=pd.DataFrame(rows); trace=pd.DataFrame(steps)
    per=df.groupby('true_brightness').agg(n=('run','count'),mean_trials=('trials','mean'),
        success_rate=('success','mean'),mean_absolute_error=('absolute_error','mean')).reset_index()
    df.to_csv(args.prefix+'_runs.csv',index=False,encoding='utf-8-sig')
    trace.to_csv(args.prefix+'_trial_details.csv',index=False,encoding='utf-8-sig')
    per.to_csv(args.prefix+'_by_brightness.csv',index=False,encoding='utf-8-sig')
    fig,axes=plt.subplots(2,2,figsize=(11,8))
    ax=axes[0,0]; ax.hist(df.trials,bins=np.arange(0.5,args.max_trials+1.6,1)); ax.set(xlabel='Trials',ylabel='Number of runs',title='Trials per run')
    ax=axes[0,1]; ax.scatter(df.true_brightness,df.estimated_brightness,s=5,alpha=.2);ax.plot([10,90],[10,90],'k--',lw=1);ax.set(xlabel='True brightness',ylabel='Estimated brightness',title='Estimation vs truth')
    ax=axes[1,0];ax.scatter(per.true_brightness,per.success_rate,s=12);ax.set(xlabel='True brightness',ylabel='Success rate',ylim=(0,1.05),title=f'Success within ±{args.tolerance} (noisy per-level)')
    ax=axes[1,1];ax.hist(df.absolute_error,bins=np.arange(-.5,82,2));ax.axvline(args.tolerance,ls='--',color='black');ax.set(xlabel='Absolute error',ylabel='Number of runs',title='Absolute estimation error')
    fig.tight_layout();fig.savefig(args.prefix+'_dashboard.png',dpi=170);plt.close(fig)
    print(f'Runs={args.runs}; max trials={args.max_trials}; tolerance=±{args.tolerance}; model={args.model_mode}')
    print(f'Success={df.success.mean():.1%}; mean trials={df.trials.mean():.2f}; mean absolute error={df.absolute_error.mean():.2f}')
    print(f'Median absolute error={df.absolute_error.median():.1f}; 90th percentile absolute error={df.absolute_error.quantile(.9):.1f}')
    print('Saved:',args.prefix+'_runs.csv',args.prefix+'_trial_details.csv',args.prefix+'_by_brightness.csv',args.prefix+'_dashboard.png')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--runs',type=int,default=1000)
    p.add_argument('--max-trials',type=int,default=6)
    p.add_argument('--tolerance',type=int,default=10)
    p.add_argument('--stop-confidence',type=float,default=0.0,help='0: always run 6 trials; e.g. 0.9: stop early if posterior mass within tolerance >=90%')
    p.add_argument('--seed',type=int,default=2026)
    p.add_argument('--smooth',type=float,default=17.0)
    p.add_argument('--prior-strength',type=float,default=2.5)
    p.add_argument('--model-mode',choices=['fitted','pair'],default='pair',help='pair: 历史点对概率图插值; fitted: 平滑心理物理曲线')
    p.add_argument('--prefix',default='adaptive_results')
    run(p.parse_args())
