using System;
using Autodesk.AutoCAD.Runtime;
using Autodesk.AutoCAD.ApplicationServices;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed class PluginEntry : IExtensionApplication
{
    private static HttpServer _server;
    private static bool _idleHooked;
    private static string _startError;

    /// <summary>
    /// 执行Initialize相关逻辑。
    /// </summary>
    public void Initialize()
    {
        try
        {
            PluginDiag.Log("Initialize()");
            PluginDiag.TryWriteToCommandLine("[CAD MCP] Initialize()");

            // 记住 CAD 主线程：WorkQueue 靠它判断"就地执行"还是"投递+阻塞等待"，
            // 否则 Initialize 自己往队列塞东西就是在等自己。
            WorkQueue.MarkMainThread();

            // 每执行完一批数据请求就主动索取一次重画：CAD 窗口失焦时不会自己重绘，
            // 否则实体已经进库、接口全报成功，画面上却要用户点一下窗口才出现。
            WorkQueue.AfterDrain = CadOps.RefreshView;

            StatusManager.Instance.StatusChangedEvent -= HandleStatusChange;
            StatusManager.Instance.StatusChangedEvent += HandleStatusChange;

            if (!_idleHooked)
            {
                Application.Idle += OnIdle;
                _idleHooked = true;
            }

            if (_server == null)
            {
                try
                {
                    _server = new HttpServer();
                    _server.Start();
                    _startError = null;
                    PluginDiag.Log("HttpServer.Start() ok");
                }
                catch (System.Exception ex)
                {
                    _startError = ex.GetType().Name + " " + ex.Message;
                    PluginDiag.Log("HttpServer.Start() failed: " + _startError);
                    PluginDiag.TryWriteToCommandLine("[CAD MCP] HttpServer.Start failed: " + ex.Message);
                }
            }

            WorkQueue.EnqueueUi(() =>
            {
                try
                {
                    StatusPalette.Show();
                    StatusPalette.AddStatusCard(DateTime.Now, "插件初始化", 100, ReadyMessage());
                }
                catch (System.Exception ex)
                {
                    PluginDiag.Log("Init status card failed: " + ex.GetType().Name + " " + ex.Message);
                }
                return null;
            });
        }
        catch (System.Exception ex)
        {
            PluginDiag.Log("Initialize failed: " + ex.GetType().Name + " " + ex.Message);
        }
    }

    private static string ReadyMessage()
    {
        var port = PluginConfig.Load().Port;
        if (_server != null && _startError == null)
        {
            return "运行状态面板已就绪，HTTP 监听在 http://127.0.0.1:" + port + "。";
        }
        // 监听没起来却照报"已就绪"，界面就永远看不出 MCP 为什么连不上这个 CAD。
        // 面板上的卡片文案含"失败"才会被判成红色 Error（见 StatusLevelDetector）。
        return "HTTP 监听启动失败（端口 " + port + "）：" + _startError
            + " —— MCP 连不上这个 CAD。若同机已开着另一个 CAD 的插件，"
            + "改本插件同目录 config.json 的 port 再重开 CAD。";
    }

    /// <summary>
    /// 执行Terminate相关逻辑。
    /// </summary>
    public void Terminate()
    {
        try
        {
            if (_server != null) _server.Stop();
        }
        catch (System.Exception)
        {
            // 忽略停止时的异常
        }
        finally
        {
            _server = null;

            // --- 清理资源：取消事件订阅和监听器 ---
            StatusManager.Instance.StatusChangedEvent -= HandleStatusChange;

            if (_idleHooked)
            {
                try
                {
                    Application.Idle -= OnIdle;
                }
                catch (System.Exception) { }
                _idleHooked = false;
            }
        }
    }

    private static void OnIdle(object sender, EventArgs e)
    {
        try
        {
            WorkQueue.DrainOnce();
        }
        catch (System.Exception ex)
        {
            PluginDiag.Log("OnIdle DrainOnce failed: " + ex.GetType().Name + " " + ex.Message);
        }
    }

    // --- 状态事件处理方法 (模拟UI更新的入口点) ---
    private static void HandleStatusChange(object sender, StatusChangedEventArgs e)
    {
        var progress = Util.Clamp(e.Progress, 0, 100);
        var taskName = e.CurrentTaskName ?? "";
        var message = e.StatusMessage ?? "";

        try
        {
            WorkQueue.EnqueueUi(() =>
            {
                try
                {
                    StatusPalette.Show();
                    StatusPalette.AddStatusCard(DateTime.Now, taskName, progress, message);
                }
                catch (System.Exception ex)
                {
                    PluginDiag.Log("HandleStatusChange ui failed: " + ex.GetType().Name + " " + ex.Message);
                }
                return null;
            });
        }
        catch (System.Exception ex)
        {
            PluginDiag.Log("HandleStatusChange failed: " + ex.GetType().Name + " " + ex.Message);
        }
    }
}
}
