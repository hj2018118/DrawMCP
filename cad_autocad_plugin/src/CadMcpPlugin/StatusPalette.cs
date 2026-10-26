using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using Autodesk.AutoCAD.Windows;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public static class StatusPalette
{
    private static readonly object Gate = new object();
    private static PaletteSet _palette;
    private static StatusPanelControl _panel;

    /// <summary>
    /// 执行Show相关逻辑。
    /// </summary>
    public static void Show()
    {
        EnsureCreated();
        _palette.Visible = true;
    }

    /// <summary>
    /// 执行AddStatusCard相关逻辑。
    /// </summary>
    public static void AddStatusCard(DateTime ts, string taskName, int progress, string message)
    {
        EnsureCreated();
        _panel.AddCard(ts, taskName, progress, message);
    }

    private static void EnsureCreated()
    {
        if (_palette != null) return;
        lock (Gate)
        {
            if (_palette != null) return;

            _panel = new StatusPanelControl();
            _palette = new PaletteSet("CAD MCP")
            {
                DockEnabled = DockSides.Left | DockSides.Right,
                Style = PaletteSetStyles.ShowPropertiesMenu | PaletteSetStyles.ShowAutoHideButton | PaletteSetStyles.ShowCloseButton,
                MinimumSize = new Size(320, 200)
            };
            _palette.Add("运行状态", _panel);
            _palette.Visible = true;
        }
    }
}

internal sealed class StatusPanelControl : UserControl
{
    private const int MaxCards = 200;
    private readonly Panel _header;
    private readonly TableLayoutPanel _headerLayout;
    private readonly TableLayoutPanel _headerLeft;
    private readonly FlowLayoutPanel _headerRight;
    private readonly FlowLayoutPanel _flow;
    private readonly Label _title;
    private readonly Label _count;
    private readonly CheckBox _autoScroll;
    private readonly Button _clearButton;
    private readonly Label _empty;
    private readonly Queue<Control> _cards = new Queue<Control>();
    private readonly Dictionary<string, StatusCardControl> _activeByTask = new Dictionary<string, StatusCardControl>(StringComparer.Ordinal);

    /// <summary>
    /// 执行StatusPanelControl相关逻辑。
    /// </summary>
    public StatusPanelControl()
    {
        Dock = DockStyle.Fill;
        BackColor = Color.FromArgb(245, 246, 248);

        _header = new Panel
        {
            Dock = DockStyle.Top,
            Height = 52,
            BackColor = Color.White
        };
        _header.Paint += (s, e) =>
        {
            using (var p = new Pen(Color.FromArgb(230, 232, 236)))
            {
                e.Graphics.DrawLine(p, 0, _header.Height - 1, _header.Width, _header.Height - 1);
            }
        };
        Controls.Add(_header);

        _headerLayout = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 2,
            RowCount = 1,
            BackColor = Color.Transparent
        };
        _headerLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f));
        _headerLayout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        _headerLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100f));
        _header.Controls.Add(_headerLayout);

        _headerLeft = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 1,
            RowCount = 2,
            Padding = new Padding(12, 6, 8, 6),
            BackColor = Color.Transparent
        };
        _headerLeft.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100f));
        _headerLeft.RowStyles.Add(new RowStyle(SizeType.Percent, 55f));
        _headerLeft.RowStyles.Add(new RowStyle(SizeType.Percent, 45f));
        _headerLayout.Controls.Add(_headerLeft, 0, 0);

        _title = new Label
        {
            AutoSize = false,
            Text = "运行状态",
            Font = new Font(Font.FontFamily, 10.5f, FontStyle.Bold),
            ForeColor = Color.FromArgb(20, 20, 20),
            Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.MiddleLeft,
            AutoEllipsis = true
        };
        _headerLeft.Controls.Add(_title, 0, 0);

        _count = new Label
        {
            AutoSize = false,
            Text = "0",
            Font = new Font(Font.FontFamily, 9.0f, FontStyle.Regular),
            ForeColor = Color.FromArgb(120, 120, 120),
            Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.TopLeft,
            AutoEllipsis = true
        };
        _headerLeft.Controls.Add(_count, 0, 1);

        _headerRight = new FlowLayoutPanel
        {
            AutoSize = true,
            FlowDirection = FlowDirection.RightToLeft,
            WrapContents = false,
            Padding = new Padding(0, 12, 12, 0),
            Margin = new Padding(0),
            BackColor = Color.Transparent
        };
        _headerLayout.Controls.Add(_headerRight, 1, 0);

        _clearButton = new Button
        {
            Text = "清空",
            AutoSize = false,
            Size = new Size(64, 26),
            FlatStyle = FlatStyle.Flat,
            BackColor = Color.White,
            ForeColor = Color.FromArgb(35, 35, 35)
        };
        _clearButton.FlatAppearance.BorderColor = Color.FromArgb(220, 222, 226);
        _clearButton.FlatAppearance.BorderSize = 1;
        _clearButton.Click += (s, e) => ClearCards();
        _clearButton.Margin = new Padding(0, 0, 0, 0);
        _headerRight.Controls.Add(_clearButton);

        _autoScroll = new CheckBox
        {
            Text = "自动滚动",
            Checked = true,
            AutoSize = true,
            ForeColor = Color.FromArgb(70, 70, 70)
        };
        _autoScroll.Margin = new Padding(0, 3, 10, 0);
        _headerRight.Controls.Add(_autoScroll);

        _flow = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.TopDown,
            WrapContents = false,
            AutoScroll = true,
            Padding = new Padding(12, 24, 12, 12),
            BackColor = Color.FromArgb(245, 246, 248)
        };
        Controls.Add(_flow);
        Controls.SetChildIndex(_flow, 0);

        _empty = new Label
        {
            Text = "暂无状态",
            AutoSize = true,
            ForeColor = Color.FromArgb(140, 140, 140),
            Font = new Font(Font.FontFamily, 9.5f, FontStyle.Regular)
        };
        _flow.Controls.Add(_empty);

        _flow.SizeChanged += (s, e) => UpdateCardWidths();
    }

    internal bool DebugHeaderOverlaps()
    {
        return _title.Bounds.IntersectsWith(_headerRight.Bounds) || _count.Bounds.IntersectsWith(_headerRight.Bounds);
    }

    internal int DebugCardCount()
    {
        return _cards.Count;
    }

    internal int DebugCardsTopPadding()
    {
        return _flow.Padding.Top;
    }

    /// <summary>
    /// 执行AddCard相关逻辑。
    /// </summary>
    public void AddCard(DateTime ts, string taskName, int progress, string message)
    {
        if (InvokeRequired)
        {
            BeginInvoke((Action)(() => AddCard(ts, taskName, progress, message)));
            return;
        }

        EnsureEmptyStateHidden();
        var p = Util.Clamp(progress, 0, 100);
        var name = taskName ?? "";
        var msg = message ?? "";
        var level = StatusLevelDetector.Detect(name, msg, p);

        if (TryUpdateExisting(ts, name, p, msg, level, out var updated))
        {
            UpdateCardWidths();
            if (_autoScroll.Checked && updated != null)
            {
                _flow.ScrollControlIntoView(updated);
            }
            return;
        }

        var card = new StatusCardControl(ts, name, p, msg, level);
        _flow.Controls.Add(card);
        _cards.Enqueue(card);
        TrackActive(card);

        while (_cards.Count > MaxCards)
        {
            var old = _cards.Dequeue();
            if (old is StatusCardControl sc)
            {
                UntrackActive(sc);
            }
            _flow.Controls.Remove(old);
            old.Dispose();
        }

        UpdateCount();
        UpdateCardWidths();
        if (_autoScroll.Checked)
        {
            _flow.ScrollControlIntoView(card);
        }
    }

    private bool TryUpdateExisting(DateTime ts, string taskName, int progress, string message, StatusLevel level, out StatusCardControl updated)
    {
        updated = null;
        if (string.IsNullOrWhiteSpace(taskName)) return false;

        if (_activeByTask.TryGetValue(taskName, out var active) && active != null && !active.IsDisposed)
        {
            active.UpdateContent(ts, taskName, progress, message, level);
            updated = active;
            if (!IsStickyTask(taskName) && progress >= 100)
            {
                _activeByTask.Remove(taskName);
            }
            return true;
        }

        if (progress >= 100)
        {
            var last = GetLastCard();
            if (last != null && string.Equals(last.TaskName, taskName, StringComparison.Ordinal) && last.Progress >= 100)
            {
                last.UpdateContent(ts, taskName, progress, message, level);
                updated = last;
                return true;
            }
        }

        return false;
    }

    private void TrackActive(StatusCardControl card)
    {
        if (card == null) return;
        if (string.IsNullOrWhiteSpace(card.TaskName)) return;
        if (IsStickyTask(card.TaskName) || card.Progress < 100)
        {
            _activeByTask[card.TaskName] = card;
        }
    }

    private void UntrackActive(StatusCardControl card)
    {
        if (card == null) return;
        if (string.IsNullOrWhiteSpace(card.TaskName)) return;
        if (_activeByTask.TryGetValue(card.TaskName, out var active) && ReferenceEquals(active, card))
        {
            _activeByTask.Remove(card.TaskName);
        }
    }

    private StatusCardControl GetLastCard()
    {
        for (var i = _flow.Controls.Count - 1; i >= 0; i--)
        {
            if (_flow.Controls[i] is StatusCardControl c) return c;
        }
        return null;
    }

    private static bool IsStickyTask(string taskName)
    {
        return (taskName ?? "").Contains("心跳");
    }

    private void ClearCards()
    {
        if (InvokeRequired)
        {
            BeginInvoke((Action)ClearCards);
            return;
        }

        foreach (Control c in _cards)
        {
            c.Dispose();
        }
        _cards.Clear();
        _activeByTask.Clear();
        _flow.Controls.Clear();
        _flow.Controls.Add(_empty);
        UpdateCount();
    }

    private void EnsureEmptyStateHidden()
    {
        if (_flow.Controls.Contains(_empty))
        {
            _flow.Controls.Remove(_empty);
        }
        UpdateCount();
    }

    private void UpdateCount()
    {
        var n = _cards.Count;
        _count.Text = string.Format("{0} 条", n);
    }

    private void UpdateCardWidths()
    {
        if (InvokeRequired)
        {
            BeginInvoke((Action)UpdateCardWidths);
            return;
        }

        var target = Math.Max(260, _flow.ClientSize.Width - _flow.Padding.Left - _flow.Padding.Right - SystemInformation.VerticalScrollBarWidth);
        foreach (Control c in _flow.Controls)
        {
            c.Width = target;
            if (c is StatusCardControl card)
            {
                card.UpdateLayoutForWidth(target);
            }
        }
    }

}

internal enum StatusLevel
{
    Info = 0,
    Success = 1,
    Warning = 2,
    Error = 3
}

internal static class StatusLevelDetector
{
    /// <summary>
    /// 执行Detect相关逻辑。
    /// </summary>
    public static StatusLevel Detect(string taskName, string message, int progress)
    {
        var p = Util.Clamp(progress, 0, 100);
        var text = ((taskName ?? "") + " " + (message ?? "")).ToLowerInvariant();
        if (text.Contains("error") || text.Contains("fail") || text.Contains("exception") || text.Contains("失败") || text.Contains("异常"))
        {
            return StatusLevel.Error;
        }
        if (text.Contains("warn") || text.Contains("warning") || text.Contains("警告"))
        {
            return StatusLevel.Warning;
        }
        if (p >= 100 || text.Contains("success") || text.Contains("done") || text.Contains("完成") || text.Contains("成功"))
        {
            return StatusLevel.Success;
        }
        return StatusLevel.Info;
    }
}

internal sealed class StatusCardControl : UserControl
{
    private DateTime _ts;
    private string _taskName;
    private int _progress;
    private string _message;
    private StatusLevel _level;

    private readonly Label _title;
    private readonly Label _meta;
    private readonly Label _badge;
    private readonly Label _body;
    private readonly ProgressBarEx _progressBar;

    private int _contentWidth;

    /// <summary>
    /// 执行StatusCardControl相关逻辑。
    /// </summary>
    public StatusCardControl(DateTime ts, string taskName, int progress, string message, StatusLevel level)
    {
        SuspendLayout();
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);

        _ts = ts;
        _taskName = taskName ?? "";
        _progress = Util.Clamp(progress, 0, 100);
        _message = message ?? "";
        _level = level;

        BackColor = Color.Transparent;
        Margin = new Padding(0, 0, 0, 12);
        MinimumSize = new Size(260, 86);

        _title = new Label
        {
            Text = _taskName,
            AutoSize = true,
            Font = new Font(Font.FontFamily, 10.0f, FontStyle.Bold),
            ForeColor = Color.FromArgb(25, 25, 25)
        };

        _meta = new Label
        {
            Text = _ts.ToString("HH:mm:ss"),
            AutoSize = true,
            Font = new Font(Font.FontFamily, 8.6f, FontStyle.Regular),
            ForeColor = Color.FromArgb(120, 120, 120)
        };

        _badge = new Label
        {
            Text = GetBadgeText(),
            AutoSize = true,
            Font = new Font(Font.FontFamily, 8.6f, FontStyle.Bold),
            ForeColor = Color.White,
            BackColor = GetAccentColor(_level),
            Padding = new Padding(8, 3, 8, 3)
        };

        _progressBar = new ProgressBarEx
        {
            Height = 6,
            Value = _progress,
            AccentColor = GetAccentColor(_level),
            TrackColor = Color.FromArgb(232, 234, 238),
            Dock = DockStyle.None
        };

        _body = new Label
        {
            Text = _message,
            AutoSize = true,
            Font = new Font(Font.FontFamily, 9.2f, FontStyle.Regular),
            ForeColor = Color.FromArgb(60, 60, 60)
        };

        Controls.Add(_title);
        Controls.Add(_meta);
        Controls.Add(_badge);
        Controls.Add(_progressBar);
        Controls.Add(_body);

        Padding = new Padding(14, 12, 14, 12);
        ResumeLayout(false);
        PerformLayout();
    }

    public string TaskName
    {
        get { return _taskName; }
    }

    public int Progress
    {
        get { return _progress; }
    }

    /// <summary>
    /// 执行UpdateContent相关逻辑。
    /// </summary>
    public void UpdateContent(DateTime ts, string taskName, int progress, string message, StatusLevel level)
    {
        _ts = ts;
        _taskName = taskName ?? "";
        _progress = Util.Clamp(progress, 0, 100);
        _message = message ?? "";
        _level = level;

        _title.Text = _taskName;
        _meta.Text = _ts.ToString("HH:mm:ss");
        _badge.Text = GetBadgeText();
        _badge.BackColor = GetAccentColor(_level);
        _progressBar.Value = _progress;
        _progressBar.AccentColor = GetAccentColor(_level);
        _body.Text = _message;

        PerformLayout();
        Invalidate();
    }

    private string GetBadgeText()
    {
        if (_level == StatusLevel.Error) return "失败";
        if (_level == StatusLevel.Warning) return "警告";
        if ((_taskName ?? "").Contains("心跳")) return "监听中";
        if (_progress >= 100) return "完成";
        if (_progress <= 0) return "等待";
        if (_progress <= 15) return "处理中";
        return string.Format("{0}%", _progress);
    }

    /// <summary>
    /// 执行UpdateLayoutForWidth相关逻辑。
    /// </summary>
    public void UpdateLayoutForWidth(int width)
    {
        _contentWidth = width;
        Width = width;
        PerformLayout();
        Invalidate();
    }

    protected override void OnLayout(LayoutEventArgs e)
    {
        base.OnLayout(e);
        if (_badge == null || _title == null || _meta == null || _progressBar == null || _body == null) return;

        var w = Math.Max(260, _contentWidth > 0 ? _contentWidth : Width);
        var inner = w - Padding.Left - Padding.Right;
        var y = Padding.Top;

        _badge.Location = new Point(Padding.Left + inner - _badge.Width, y);
        _title.Location = new Point(Padding.Left, y + 1);
        _title.MaximumSize = new Size(Math.Max(0, inner - _badge.Width - 10), 0);

        y += _title.Height + 4;
        _meta.Location = new Point(Padding.Left, y);
        y += _meta.Height + 10;

        _progressBar.Location = new Point(Padding.Left, y);
        _progressBar.Width = inner;
        y += _progressBar.Height + 10;

        _body.Location = new Point(Padding.Left, y);
        _body.MaximumSize = new Size(inner, 0);
        _body.AutoSize = true;
        y += _body.Height;

        Height = Math.Max(MinimumSize.Height, y + Padding.Bottom);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;

        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        var shadow = new Rectangle(rect.X + 1, rect.Y + 2, rect.Width - 1, rect.Height - 1);
        using (var shadowPath = RoundedRect(shadow, 10))
        using (var shadowBrush = new SolidBrush(Color.FromArgb(18, 0, 0, 0)))
        {
            e.Graphics.FillPath(shadowBrush, shadowPath);
        }

        using (var path = RoundedRect(rect, 10))
        using (var bg = new SolidBrush(Color.White))
        using (var border = new Pen(Color.FromArgb(226, 228, 232)))
        {
            e.Graphics.FillPath(bg, path);
            e.Graphics.DrawPath(border, path);
        }

        var accent = new Rectangle(0, 10, 4, Height - 20);
        using (var accentBrush = new SolidBrush(GetAccentColor(_level)))
        using (var accentPath = RoundedRect(accent, 2))
        {
            e.Graphics.FillPath(accentBrush, accentPath);
        }
    }

    private static GraphicsPath RoundedRect(Rectangle bounds, int radius)
    {
        var r = Math.Max(1, radius);
        var d = r * 2;
        var path = new GraphicsPath();
        path.StartFigure();
        path.AddArc(bounds.Left, bounds.Top, d, d, 180, 90);
        path.AddArc(bounds.Right - d, bounds.Top, d, d, 270, 90);
        path.AddArc(bounds.Right - d, bounds.Bottom - d, d, d, 0, 90);
        path.AddArc(bounds.Left, bounds.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    private static Color GetAccentColor(StatusLevel level)
    {
        switch (level)
        {
            case StatusLevel.Success: return Color.FromArgb(34, 197, 94);
            case StatusLevel.Warning: return Color.FromArgb(245, 158, 11);
            case StatusLevel.Error: return Color.FromArgb(239, 68, 68);
            default: return Color.FromArgb(59, 130, 246);
        }
    }
}

internal sealed class ProgressBarEx : Control
{
    private int _value;

    public int Value
    {
        get { return _value; }
        set
        {
            _value = Util.Clamp(value, 0, 100);
            Invalidate();
        }
    }

    public Color AccentColor { get; set; }
    public Color TrackColor { get; set; }

    /// <summary>
    /// 执行ProgressBarEx相关逻辑。
    /// </summary>
    public ProgressBarEx()
    {
        DoubleBuffered = true;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
        Height = 6;
        AccentColor = Color.FromArgb(59, 130, 246);
        TrackColor = Color.FromArgb(232, 234, 238);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        using (var path = RoundedRect(rect, Height / 2))
        using (var bg = new SolidBrush(TrackColor))
        {
            e.Graphics.FillPath(bg, path);
        }

        var fillW = (int)Math.Round((Width) * (Value / 100.0));
        if (fillW <= 0) return;

        var fill = new Rectangle(0, 0, Math.Max(1, fillW), Height - 1);
        using (var fillPath = RoundedRect(fill, Height / 2))
        using (var fg = new SolidBrush(AccentColor))
        {
            e.Graphics.FillPath(fg, fillPath);
        }
    }

    private static GraphicsPath RoundedRect(Rectangle bounds, int radius)
    {
        var r = Math.Max(1, radius);
        var d = r * 2;
        var path = new GraphicsPath();
        path.StartFigure();
        path.AddArc(bounds.Left, bounds.Top, d, d, 180, 90);
        path.AddArc(bounds.Right - d, bounds.Top, d, d, 270, 90);
        path.AddArc(bounds.Right - d, bounds.Bottom - d, d, d, 0, 90);
        path.AddArc(bounds.Left, bounds.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }
}
}
