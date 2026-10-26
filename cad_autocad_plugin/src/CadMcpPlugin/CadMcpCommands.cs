using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;
using Autodesk.AutoCAD.Runtime;

namespace CadMcpPlugin
{
/// <summary>
/// CAD、MCP 相关类型封装。
/// </summary>
public sealed class CadMcpCommands
{
    [CommandMethod("CADMCP_TESTSTATUS")]
    /// <summary>
    /// 执行TestStatus相关逻辑。
    /// </summary>
    public void TestStatus()
    {
        new PluginEntry().Initialize();
        StatusPalette.Show();
        StatusPalette.AddStatusCard(DateTime.Now, "手动测试", 100, "如果你看到这条，说明面板渲染正常。");
        PluginDiag.TryWriteToCommandLine("[CAD MCP] 已写入测试状态卡片。");
    }

    [CommandMethod("CADMCP_UITEST")]
    /// <summary>
    /// 执行UiTest相关逻辑。
    /// </summary>
    public void UiTest()
    {
        new PluginEntry().Initialize();

        var failures = new List<string>();
        try
        {
            using (var form = new Form())
            {
                form.ShowInTaskbar = false;
                form.FormBorderStyle = FormBorderStyle.None;
                form.StartPosition = FormStartPosition.Manual;
                form.Location = new Point(-32000, -32000);

                var panel = new StatusPanelControl();
                panel.Dock = DockStyle.Fill;
                form.Controls.Add(panel);

                var sizes = new[] { new Size(240, 280), new Size(280, 280), new Size(320, 280), new Size(420, 280) };
                foreach (var s in sizes)
                {
                    form.Size = s;
                    form.PerformLayout();
                    panel.AddCard(DateTime.Now, "服务初始化", 10, "HTTP监听器启动，等待客户端连接...");
                    panel.AddCard(DateTime.Now, "服务心跳", 10, "正在监听端口，等待传入请求...");
                    panel.AddCard(DateTime.Now, "超长任务名称超长任务名称超长任务名称超长任务名称", 10, "超长消息超长消息超长消息超长消息超长消息超长消息...");

                    if (panel.DebugHeaderOverlaps())
                    {
                        failures.Add("header_overlaps@" + s.Width + "x" + s.Height);
                    }
                }

                for (var i = 0; i < 260; i++)
                {
                    panel.AddCard(DateTime.Now, "压力测试#" + i, i % 101, "idx=" + i);
                }
                if (panel.DebugCardCount() > 200)
                {
                    failures.Add("card_count_exceeds_200");
                }
                if (panel.DebugCardsTopPadding() < 16)
                {
                    failures.Add("cards_top_padding_too_small");
                }
            }
        }
        catch (System.Exception ex)
        {
            failures.Add("exception:" + ex.GetType().Name + ":" + ex.Message);
        }

        if (failures.Count == 0)
        {
            StatusPalette.Show();
            StatusPalette.AddStatusCard(DateTime.Now, "UI测试", 100, "通过");
            PluginDiag.TryWriteToCommandLine("[CAD MCP] UI 测试通过。");
        }
        else
        {
            StatusPalette.Show();
            StatusPalette.AddStatusCard(DateTime.Now, "UI测试", 100, string.Join(";", failures));
            PluginDiag.TryWriteToCommandLine("[CAD MCP] UI 测试失败: " + string.Join(";", failures));
        }
    }
}
}
