using System;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed class StatusChangedEventArgs : EventArgs
{
    public string CurrentTaskName { get; private set; }
    public int Progress { get; private set; }
    public string StatusMessage { get; private set; }

    /// <summary>
    /// 执行StatusChangedEventArgs相关逻辑。
    /// </summary>
    public StatusChangedEventArgs(string currentTaskName, int progress, string statusMessage)
    {
        CurrentTaskName = currentTaskName ?? "";
        Progress = progress;
        StatusMessage = statusMessage ?? "";
    }
}

/// <summary>
/// 类型封装。
/// </summary>
public sealed class StatusManager
{
    private static readonly StatusManager _instance = new StatusManager();

    public static StatusManager Instance
    {
        get { return _instance; }
    }

    public event EventHandler<StatusChangedEventArgs> StatusChangedEvent;

    private StatusManager()
    {
    }

    /// <summary>
    /// 执行SetStatus相关逻辑。
    /// </summary>
    public void SetStatus(string taskName, int progress, string message)
    {
        var args = new StatusChangedEventArgs(taskName, progress, message);
        var handler = StatusChangedEvent;
        if (handler != null)
        {
            handler(this, args);
        }
    }
}
}
