using System;
using System.Collections.Concurrent;
using System.Threading.Tasks;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed class WorkItem
{
    public Func<object> Run { get; }
    public TaskCompletionSource<object> Tcs { get; }

    /// <summary>
    /// 过了这个时间点就不必再执行：桥侧早已超时放弃，此刻补执行会造成
    /// "用户看到失败、图里却多了一份东西"，而且非幂等操作没法回滚。
    /// </summary>
    public DateTime DeadlineUtc { get; }

    /// <summary>
    /// 执行WorkItem相关逻辑。
    /// </summary>
    public WorkItem(Func<object> run, DateTime deadlineUtc)
    {
        Run = run ?? throw new ArgumentNullException(nameof(run));
        Tcs = new TaskCompletionSource<object>();
        DeadlineUtc = deadlineUtc;
    }
}

/// <summary>
/// 类型封装。
/// </summary>
public static class WorkQueue
{
    // 比桥端的 30s 超时略短，保证放弃判定发生在插件里而不是网络层
    private const int DefaultDeadlineMs = 25000;

    private static readonly ConcurrentQueue<WorkItem> Queue = new ConcurrentQueue<WorkItem>();
    private static readonly ConcurrentQueue<WorkItem> UiQueue = new ConcurrentQueue<WorkItem>();

    /// <summary>
    /// 每次真正执行过数据请求之后要做的收尾（由 PluginEntry 接成"强制重画"）。
    ///
    /// CAD 窗口在失焦时不会自己重绘：实体确实已经写进数据库，所有查询接口都报成功，
    /// 但画面上要等用户点一下窗口才出现 —— 于是"接口说成功、用户看着没画"。
    /// 放在这里而不是每个写接口里，是因为只有这一层知道"刚刚在 CAD 主线程上跑过东西"。
    /// 用钩子而不是直接调 CadOps，是为了让这个文件不依赖任何 CAD 类型。
    /// </summary>
    public static Action AfterDrain;

    /// <summary>
    /// 当前排队中的请求数；/health 用它报告真实积压，写死 0 会让桥端无法退避。
    /// </summary>
    public static int Count => Queue.Count + UiQueue.Count;

    /// <summary>
    /// 正在执行的那一项的放弃时刻；不在跑东西时是 DateTime.MaxValue。
    ///
    /// 为什么长任务要自己看它：排队期限只拦得住「还没开始跑」的项，
    /// 一旦开跑，一个几百步的批会独占 CAD 主线程直到跑完——期间连读接口都得等它，
    /// 桥端 30 秒超时后插件仍在继续做一件没人等的活。实测就是这个把队列堵死的。
    /// </summary>
    public static DateTime CurrentDeadlineUtc = DateTime.MaxValue;

    /// <summary>
    /// 预算是否已经见底。留 1.5 秒余量给结果序列化与回写，别卡着最后一毫秒才停手。
    /// </summary>
    public static bool OutOfBudget(int reserveMs = 1500)
    {
        return DateTime.UtcNow.AddMilliseconds(reserveMs) > CurrentDeadlineUtc;
    }

    /// <summary>
    /// 执行Enqueue相关逻辑。
    /// </summary>
    public static Task<object> Enqueue(Func<object> run)
    {
        if (run == null)
        {
            throw new ArgumentNullException(nameof(run));
        }
        var wi = new WorkItem(run, DateTime.UtcNow.AddMilliseconds(DefaultDeadlineMs));
        Queue.Enqueue(wi);
        return wi.Tcs.Task;
    }

    /// <summary>
    /// 状态卡这类纯界面工作走独立队列：它们不该占用数据请求的每次空闲额度，
    /// 也没有等待方，不能用超时把它们丢掉。
    /// </summary>
    public static Task<object> EnqueueUi(Func<object> run)
    {
        if (run == null)
        {
            throw new ArgumentNullException(nameof(run));
        }
        var wi = new WorkItem(run, DateTime.MaxValue);
        UiQueue.Enqueue(wi);
        return wi.Tcs.Task;
    }

    /// <summary>
    /// 执行DrainOnce相关逻辑。
    /// </summary>
    public static void DrainOnce(int max = 16, int maxUi = 8)
    {
        var n = 0;
        while (n < max && Queue.TryDequeue(out var wi))
        {
            n++;
            if (DateTime.UtcNow > wi.DeadlineUtc)
            {
                wi.Tcs.TrySetResult(
                    JsonUtil.Obj(
                        "ok",
                        false,
                        "error",
                        "deadline_expired",
                        "message",
                        "CAD 主线程在期限内没有空闲，本次操作未执行（请重试或先关闭模态对话框）"
                    )
                );
                continue;
            }
            try
            {
                // 把放弃时刻交给正在跑的活自己看：长任务（批量下发）要能主动让位，
                // 而不是跑完几百步才发现没人等了
                CurrentDeadlineUtc = wi.DeadlineUtc;
                var r = wi.Run();
                wi.Tcs.TrySetResult(r);
            }
            catch (Exception ex)
            {
                PluginDiag.Log("WorkQueue item failed: " + ex.GetType().Name + " " + ex.Message);
                wi.Tcs.TrySetException(ex);
            }
            finally
            {
                CurrentDeadlineUtc = DateTime.MaxValue;
            }
        }

        var u = 0;
        while (u < maxUi && UiQueue.TryDequeue(out var ui))
        {
            u++;
            try
            {
                ui.Tcs.TrySetResult(ui.Run());
            }
            catch (Exception ex)
            {
                PluginDiag.Log("WorkQueue ui item failed: " + ex.GetType().Name + " " + ex.Message);
                ui.Tcs.TrySetCanceled();
            }
        }

        // 只在真的跑过数据请求时重画：纯排队/超时的那一轮没有改动可展示
        if (n > 0 && AfterDrain != null)
        {
            try
            {
                AfterDrain();
            }
            catch (Exception ex)
            {
                PluginDiag.Log("AfterDrain failed: " + ex.GetType().Name + " " + ex.Message);
            }
        }
    }
}
}
