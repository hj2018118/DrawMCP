using System;
using System.Collections.Concurrent;
using System.Threading;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed class WorkItem
{
    public Func<object> Run { get; }

    /// <summary>
    /// 过了这个时间点就不必再执行：桥侧早已超时放弃，此刻补执行会造成
    /// "用户看到失败、图里却多了一份东西"，而且非幂等操作没法回滚。
    /// </summary>
    public DateTime DeadlineUtc { get; }

    // .NET 4.0 没有 TaskCompletionSource：等待方（HTTP 线程）靠这个事件阻塞，
    // 主线程跑完后把结果/异常放进字段再 Set。
    private readonly ManualResetEventSlim _done = new ManualResetEventSlim(false);

    public object Result;
    public Exception Error;

    // 等待方已经超时走人的标记（跨线程读写，走 Volatile 保证主线程看得见）
    private int _abandoned;

    /// <summary>
    /// 等待方已经超时走人：主线程再拿到这一项时必须直接丢弃，绝不补执行。
    /// </summary>
    public bool Abandoned
    {
        get { return Thread.VolatileRead(ref _abandoned) != 0; }
    }

    /// <summary>
    /// 执行Abandon相关逻辑。
    /// </summary>
    public void Abandon()
    {
        Thread.VolatileWrite(ref _abandoned, 1);
    }

    /// <summary>
    /// 执行WorkItem相关逻辑。
    /// </summary>
    public WorkItem(Func<object> run, DateTime deadlineUtc)
    {
        if (run == null)
        {
            throw new ArgumentNullException("run");
        }
        Run = run;
        DeadlineUtc = deadlineUtc;
    }

    /// <summary>
    /// 主线程执行完毕：存好结果或异常，再放行等待方。
    /// </summary>
    public void Complete(object result, Exception error)
    {
        Result = result;
        Error = error;
        _done.Set();
    }

    /// <summary>
    /// 等待主线程执行完；timeoutMs 内没跑完返回 false。
    /// </summary>
    public bool Wait(int timeoutMs)
    {
        return _done.Wait(timeoutMs);
    }
}

/// <summary>
/// 类型封装。
/// </summary>
public static class WorkQueue
{
    // 比桥端的 30s 超时略短，保证放弃判定发生在插件里而不是网络层
    private const int DefaultDeadlineMs = 25000;

    // 状态卡这类纯界面工作没有等待方，等不到主线程空闲就放手（项仍留在队列里，
    // 等主线程空下来照旧会跑），不能把 HTTP 线程永久摁死在这儿。
    private const int UiWaitMs = 250;

    private static readonly ConcurrentQueue<WorkItem> Queue = new ConcurrentQueue<WorkItem>();
    private static readonly ConcurrentQueue<WorkItem> UiQueue = new ConcurrentQueue<WorkItem>();

    /// <summary>
    /// CAD 主线程的托管线程 id（0=还没记录过）。
    ///
    /// 投递到主线程的前提是"调用方不是主线程"：Initialize / Idle / 正在 DrainOnce 里跑的
    /// CadOps 都在主线程上，这时候再往队列塞东西并等它，就是自己等自己 —— 死锁。
    /// 所以主线程上一律就地执行。
    /// </summary>
    private static int _mainThreadId;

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
    public static int Count
    {
        get { return Queue.Count + UiQueue.Count; }
    }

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
    public static bool OutOfBudget(int reserveMs)
    {
        return DateTime.UtcNow.AddMilliseconds(reserveMs) > CurrentDeadlineUtc;
    }

    public static bool OutOfBudget()
    {
        return OutOfBudget(1500);
    }

    /// <summary>
    /// 登记 CAD 主线程（Initialize 与每次 Idle 都调一次，谁先到算谁）。
    /// </summary>
    public static void MarkMainThread()
    {
        _mainThreadId = Thread.CurrentThread.ManagedThreadId;
    }

    private static bool IsMainThread()
    {
        var id = _mainThreadId;
        return id != 0 && Thread.CurrentThread.ManagedThreadId == id;
    }

    /// <summary>
    /// 把委托投递到 CAD 主线程并阻塞等结果（同步版 Enqueue，语义与原来的
    /// TaskCompletionSource 版一致：CAD 操作绝不跑在 HTTP 线程上）。
    /// </summary>
    public static object Enqueue(Func<object> run)
    {
        if (run == null)
        {
            throw new ArgumentNullException("run");
        }
        var wi = new WorkItem(run, DateTime.UtcNow.AddMilliseconds(DefaultDeadlineMs));
        if (IsMainThread())
        {
            return RunInline(wi);
        }
        Queue.Enqueue(wi);

        var waitMs = (int)(wi.DeadlineUtc - DateTime.UtcNow).TotalMilliseconds;
        if (waitMs < 1)
        {
            waitMs = 1;
        }
        if (!wi.Wait(waitMs))
        {
            // 主线程始终没空：标记放弃，DrainOnce 拿到这一项时直接丢掉，不补执行
            wi.Abandon();
            return DeadlineExpired();
        }
        if (wi.Error != null)
        {
            // 原来是 Tcs.SetException + await 重抛，路由外层的 catch 会把它写成 500
            throw wi.Error;
        }
        return wi.Result;
    }

    /// <summary>
    /// 状态卡这类纯界面工作走独立队列：它们不该占用数据请求的每次空闲额度，
    /// 也没有等待方，不能用超时把它们丢掉。
    /// </summary>
    public static object EnqueueUi(Func<object> run)
    {
        if (run == null)
        {
            throw new ArgumentNullException("run");
        }
        var wi = new WorkItem(run, DateTime.MaxValue);
        if (IsMainThread())
        {
            return RunInlineUi(wi);
        }
        UiQueue.Enqueue(wi);
        // 等不到也没关系：项还在队列里，主线程空下来会照跑
        wi.Wait(UiWaitMs);
        return wi.Error == null ? wi.Result : null;
    }

    /// <summary>
    /// 执行DrainOnce相关逻辑。
    /// </summary>
    public static void DrainOnce(int max, int maxUi)
    {
        MarkMainThread();

        var n = 0;
        WorkItem wi;
        while (n < max && Queue.TryDequeue(out wi))
        {
            n++;
            if (wi.Abandoned || DateTime.UtcNow > wi.DeadlineUtc)
            {
                // 等待方早已超时离开，这里补执行只会造成"接口报失败、图里却多了一份东西"
                continue;
            }
            try
            {
                // 把放弃时刻交给正在跑的活自己看：长任务（批量下发）要能主动让位，
                // 而不是跑完几百步才发现没人等了
                CurrentDeadlineUtc = wi.DeadlineUtc;
                var r = wi.Run();
                wi.Complete(r, null);
            }
            catch (Exception ex)
            {
                PluginDiag.Log("WorkQueue item failed: " + ex.GetType().Name + " " + ex.Message);
                wi.Complete(null, ex);
            }
            finally
            {
                CurrentDeadlineUtc = DateTime.MaxValue;
            }
        }

        var u = 0;
        WorkItem ui;
        while (u < maxUi && UiQueue.TryDequeue(out ui))
        {
            u++;
            try
            {
                ui.Complete(ui.Run(), null);
            }
            catch (Exception ex)
            {
                PluginDiag.Log("WorkQueue ui item failed: " + ex.GetType().Name + " " + ex.Message);
                ui.Complete(null, ex);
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

    public static void DrainOnce()
    {
        DrainOnce(16, 8);
    }

    /// <summary>
    /// 已经在主线程上：就地跑完并把结果/异常交回调用方（异常照原样重抛）。
    /// </summary>
    private static object RunInline(WorkItem wi)
    {
        try
        {
            var r = wi.Run();
            wi.Complete(r, null);
        }
        catch (Exception ex)
        {
            PluginDiag.Log("WorkQueue item failed: " + ex.GetType().Name + " " + ex.Message);
            wi.Complete(null, ex);
        }
        if (wi.Error != null)
        {
            throw wi.Error;
        }
        return wi.Result;
    }

    private static object RunInlineUi(WorkItem wi)
    {
        try
        {
            wi.Complete(wi.Run(), null);
        }
        catch (Exception ex)
        {
            PluginDiag.Log("WorkQueue ui item failed: " + ex.GetType().Name + " " + ex.Message);
            wi.Complete(null, ex);
        }
        return wi.Error == null ? wi.Result : null;
    }

    private static object DeadlineExpired()
    {
        return JsonUtil.Obj(
            "ok",
            false,
            "error",
            "deadline_expired",
            "message",
            "CAD 主线程在期限内没有空闲，本次操作未执行（请重试或先关闭模态对话框）"
        );
    }
}
}
