using System;
using System.Net;
using System.Text;
using System.Threading;
using Autodesk.AutoCAD.Geometry;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private readonly PluginConfig _cfg;
    private HttpListener _listener;
    private Thread _loop;
    private volatile bool _stopping;
    private int _initCompleted;

    /// <summary>
    /// 执行HttpServer相关逻辑。
    /// </summary>
    public HttpServer()
    {
        _cfg = PluginConfig.Load();
    }

    /// <summary>
    /// 执行Start相关逻辑。
    /// </summary>
    public void Start()
    {
        if (_listener != null)
        {
            return;
        }

        var l = new HttpListener();
        l.Prefixes.Add(string.Format("http://127.0.0.1:{0}/", _cfg.Port));
        l.Start();
        _listener = l;
        _stopping = false;
        // .NET 4.0 没有 GetContextAsync：接受循环跑在后台线程上，用阻塞的 GetContext()
        _loop = new Thread(AcceptLoop);
        _loop.IsBackground = true;
        _loop.Name = "CadMcpHttp";
        _loop.Start();
    }

    /// <summary>
    /// 执行Stop相关逻辑。
    /// </summary>
    public void Stop()
    {
        _stopping = true;
        var l = _listener;
        try
        {
            if (l != null) l.Stop();
        }
        catch
        {
        }
        try
        {
            if (l != null) l.Close();
        }
        catch
        {
        }
        _listener = null;
        _loop = null;
    }

    private void AcceptLoop()
    {
        // --- 状态管理开始 (AcceptLoop 开始) ---
        StatusManager.Instance.SetStatus("服务初始化", 10, string.Format("HTTP监听器启动，监听 http://127.0.0.1:{0}/ ，等待客户端首次请求...", _cfg.Port));

        var l = _listener;
        if (l == null)
        {
            return;
        }

        try
        {
            while (!_stopping)
            {
                // --- 状态过程更新示例: 在每次循环迭代前通知用户仍在等待连接---
                StatusManager.Instance.SetStatus(
                    "服务心跳",
                    Util.Clamp(10 + (int)(Math.Sin(DateTime.Now.Ticks / TimeSpan.TicksPerSecond * Math.PI)), 5, 15),
                    string.Format("监听中：等待客户端请求（http://127.0.0.1:{0}/）", _cfg.Port)
                );

                HttpListenerContext ctx;
                try
                {
                    ctx = l.GetContext();
                }
                catch (Exception)
                {
                    // Stop()/Close() 会让阻塞中的 GetContext 抛异常，这是预期的退出信号
                    break;
                }

                if (_stopping)
                {
                    break;
                }

                if (Interlocked.Exchange(ref _initCompleted, 1) == 0)
                {
                    StatusManager.Instance.SetStatus(
                        "服务初始化",
                        100,
                        string.Format("已接收到客户端首次请求（来源 {0}），服务已就绪。", ctx.Request.RemoteEndPoint)
                    );
                }
                Handle(ctx);
            }
        }
        finally
        {
            // --- 状态管理结束 ---
            StatusManager.Instance.SetStatus("服务关闭", 100, "HTTP监听器已安全停止。");
        }
    }

    private void Handle(HttpListenerContext ctx)
    {
        var remote = ctx.Request.RemoteEndPoint != null ? ctx.Request.RemoteEndPoint.ToString() : "unknown";
        var path = ctx.Request.Url != null ? ctx.Request.Url.AbsolutePath : "/";
        var method = (ctx.Request.HttpMethod ?? "GET").ToUpperInvariant();
        var finalMsg = "";
        var matched = false;
        var error = false;
        var responded = false;

        StatusManager.Instance.SetStatus("处理HTTP请求", 10, string.Format("处理中：{0} {1}（来源 {2}）", method, path, remote));

        try
        {
            if (!Authorize(ctx.Request))
            {
                responded = true;
                WriteJson(ctx, 401, JsonUtil.Obj("ok", false, "error", "unauthorized"));
                finalMsg = "未授权：缺少有效的 Bearer Token。";
                return;
            }

            matched = TryHandleDiagnostics(ctx, method, path);
            if (!matched) matched = TryHandleDocuments(ctx, method, path);
            if (!matched) matched = TryHandleQuery(ctx, method, path);
            if (!matched) matched = TryHandleTextSearch(ctx, method, path);
            if (!matched) matched = TryHandleMeasure(ctx, method, path);
            if (!matched) matched = TryHandleBatch(ctx, method, path);
            if (!matched) matched = TryHandleResources(ctx, method, path);
            if (!matched) matched = TryHandleDocumentData(ctx, method, path);
            if (!matched) matched = TryHandleGeometry(ctx, method, path);
            if (!matched) matched = TryHandleLayers(ctx, method, path);
            if (!matched) matched = TryHandleEntities(ctx, method, path);
            if (!matched) matched = TryHandleBlocksInspect(ctx, method, path);
            if (!matched) matched = TryHandleBlocks(ctx, method, path);
            if (!matched) matched = TryHandleEdit(ctx, method, path);
            if (!matched) matched = TryHandleViewExport(ctx, method, path);
            if (matched)
            {
                finalMsg = string.Format("完成：{0} {1}。", method, path);
                return;
            }
            responded = true;
            WriteJson(ctx, 404, JsonUtil.Obj("ok", false, "error", "not found"));
            finalMsg = string.Format("未匹配路由：{0} {1}。", method, path);
        }
        catch (System.Exception ex)
        {
            error = true;
            finalMsg = string.Format("失败：{0} {1}", ex.GetType().Name, ex.Message);
            // 路由可能已经写了一半响应；再写一次会拼出残缺 JSON，客户端拿到的是解析错误而不是真实原因
            if (!responded)
            {
                try
                {
                    responded = true;
                    WriteJson(ctx, 500, JsonUtil.Obj("ok", false, "error", ex.GetType().Name, "message", ex.Message));
                }
                catch (System.Exception writeEx)
                {
                    finalMsg = string.Format("失败：{0}（且 500 响应也没写出去：{1}）", ex.Message, writeEx.GetType().Name);
                }
            }
        }
        finally
        {
            if (string.IsNullOrWhiteSpace(finalMsg))
            {
                finalMsg = error ? "失败：处理过程中发生异常。" : (matched ? string.Format("完成：{0} {1}。", method, path) : string.Format("完成：{0} {1}。", method, path));
            }
            StatusManager.Instance.SetStatus("处理HTTP请求", 100, finalMsg);
        }
    }

    private bool Authorize(HttpListenerRequest req)
    {
        if (string.IsNullOrWhiteSpace(_cfg.Token))
        {
            return true;
        }
        var h = req.Headers["Authorization"] ?? "";
        if (!h.StartsWith("Bearer ", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        var token = h.Substring("Bearer ".Length).Trim();
        return string.Equals(token, _cfg.Token, StringComparison.Ordinal);
    }

    private static void WriteJson(HttpListenerContext ctx, int statusCode, object obj)
    {
        var s = JsonUtil.Write(obj);
        var bytes = Encoding.UTF8.GetBytes(s);
        ctx.Response.StatusCode = statusCode;
        ctx.Response.ContentType = "application/json; charset=utf-8";
        ctx.Response.ContentLength64 = bytes.Length;
        ctx.Response.OutputStream.Write(bytes, 0, bytes.Length);
        try
        {
            ctx.Response.OutputStream.Close();
        }
        catch
        {
        }
    }
}
}
