using System;
using System.Net;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private bool TryHandleBatch(HttpListenerContext ctx, string method, string path)
    {
        if (method == "POST" && string.Equals(path, "/batch", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var atomic = true;
            if (body.ContainsKey("atomic") && body["atomic"] != null)
            {
                atomic = Convert.ToBoolean(body["atomic"]);
            }
            var ops = body.ContainsKey("ops") ? body["ops"] : null;
            var data = WorkQueue.Enqueue(() => CadOps.Batch(atomic, ops));
            WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false));
            return true;
        }
        return false;
    }
}
}
