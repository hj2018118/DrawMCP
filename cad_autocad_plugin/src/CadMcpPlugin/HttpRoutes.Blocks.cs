using System;
using System.Collections.Generic;
using System.Net;
using System.Threading.Tasks;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private async Task<bool> TryHandleBlocks(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/blocks", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.ListBlocks()).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/blocks/insert", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var blockName = body.ContainsKey("block_name") ? Convert.ToString(body["block_name"]) : null;
            var x = Convert.ToDouble(body["x"]);
            var y = Convert.ToDouble(body["y"]);
            var scale = body.ContainsKey("scale") ? Convert.ToDouble(body["scale"]) : 1.0;
            var rotationDeg = body.ContainsKey("rotation_deg") ? Convert.ToDouble(body["rotation_deg"]) : 0.0;
            var layer = body.ContainsKey("layer") ? Convert.ToString(body["layer"]) : null;
            var data = await WorkQueue.Enqueue(() => CadOps.InsertBlock(blockName, x, y, scale, rotationDeg, layer)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/blocks/create", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var blockName = body.ContainsKey("block_name") ? Convert.ToString(body["block_name"]) : null;
            var baseX = body.ContainsKey("base_x") ? Convert.ToDouble(body["base_x"]) : 0.0;
            var baseY = body.ContainsKey("base_y") ? Convert.ToDouble(body["base_y"]) : 0.0;
            var eraseSource = body.ContainsKey("erase_source") && Convert.ToBoolean(body["erase_source"]);
            var ids = new List<string>();
            object rawIds;
            if (body.TryGetValue("entity_ids", out rawIds))
            {
                var arr = rawIds as System.Collections.IEnumerable;
                if (arr != null)
                {
                    foreach (var it in arr)
                    {
                        ids.Add(Convert.ToString(it));
                    }
                }
            }
            var data = await WorkQueue.Enqueue(() => CadOps.CreateBlock(blockName, baseX, baseY, ids, eraseSource)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}
