using System;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.PlottingServices;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public static class PdfPlot
{
    /// <summary>
    /// 执行PlotToPdf相关逻辑。
    /// </summary>
    public static void PlotToPdf(Document doc, string outputPath, string layoutName)
    {
        var db = doc.Database;
        using (var tr = db.TransactionManager.StartTransaction())
        {
            var lm = LayoutManager.Current;
            var currentLayout = string.IsNullOrWhiteSpace(layoutName) ? lm.CurrentLayout : layoutName;
            var layoutId = lm.GetLayoutId(currentLayout);
            var layout = (Layout)tr.GetObject(layoutId, OpenMode.ForRead);

            var ps = new PlotSettings(layout.ModelType);
            ps.CopyFrom(layout);

            var psv = PlotSettingsValidator.Current;
            psv.SetPlotConfigurationName(ps, "DWG To PDF.pc3", null);
            psv.RefreshLists(ps);
            psv.SetPlotType(ps, Autodesk.AutoCAD.DatabaseServices.PlotType.Extents);
            psv.SetUseStandardScale(ps, true);
            psv.SetStdScaleType(ps, StdScaleType.ScaleToFit);
            psv.SetPlotCentered(ps, true);

            var pi = new PlotInfo();
            pi.Layout = layoutId;
            pi.OverrideSettings = ps;

            var piv = new PlotInfoValidator();
            piv.MediaMatchingPolicy = MatchingPolicy.MatchEnabled;
            piv.Validate(pi);

            if (PlotFactory.ProcessPlotState != ProcessPlotState.NotPlotting)
            {
                throw new InvalidOperationException("Plot is already in progress");
            }

            using (var pe = PlotFactory.CreatePublishEngine())
            using (var ppd = new PlotProgressDialog(false, 1, true))
            {
                ppd.set_PlotMsgString(PlotMessageIndex.DialogTitle, "Plot Progress");
                ppd.set_PlotMsgString(PlotMessageIndex.CancelJobButtonMessage, "Cancel Job");
                ppd.set_PlotMsgString(PlotMessageIndex.CancelSheetButtonMessage, "Cancel Sheet");
                ppd.set_PlotMsgString(PlotMessageIndex.SheetSetProgressCaption, "Sheet Set Progress");
                ppd.set_PlotMsgString(PlotMessageIndex.SheetProgressCaption, "Sheet Progress");
                ppd.LowerPlotProgressRange = 0;
                ppd.UpperPlotProgressRange = 100;
                ppd.PlotProgressPos = 0;

                ppd.OnBeginPlot();
                ppd.IsVisible = false;

                var docName = doc.Name;
                pe.BeginPlot(ppd, null);
                pe.BeginDocument(pi, docName, null, 1, true, outputPath);
                var ppi = new PlotPageInfo();
                pe.BeginPage(ppi, pi, true, null);
                pe.BeginGenerateGraphics(null);
                pe.EndGenerateGraphics(null);
                pe.EndPage(null);
                pe.EndDocument(null);
                pe.EndPlot(null);

                ppd.OnEndPlot();
            }
            tr.Commit();
        }
    }
}
}
