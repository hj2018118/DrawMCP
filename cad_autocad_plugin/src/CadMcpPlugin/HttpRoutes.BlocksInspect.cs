using System;
using System.Net;
using System.Threading.Tasks;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public sealed partial class HttpServer
{
    private async Task<bool> TryHandleBlocksInspect(HttpListenerContext ctx, string method, string path)
    {
        if (method == "GET" && string.Equals(path, "/blocks/definition", StringComparison.OrdinalIgnoreCase))
        {
            var data = await WorkQueue.Enqueue(() => CadOps.GetBlockDefinition(ctx.Request.QueryString)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        if (method == "POST" && string.Equals(path, "/blocks/expand", StringComparison.OrdinalIgnoreCase))
        {
            var body = JsonUtil.ReadObject(ctx.Request.InputStream);
            var entityId = body.ContainsKey("entity_id") ? Convert.ToString(body["entity_id"]) : null;
            var depth = body.ContainsKey("depth") ? Convert.ToInt32(body["depth"]) : 1;
            var includeGeometry = !body.ContainsKey("include_geometry") || body["include_geometry"] == null ? true : Convert.ToBoolean(body["include_geometry"]);
            var maxEntities = body.ContainsKey("max_entities") ? Convert.ToInt32(body["max_entities"]) : int.MaxValue;
            var includeLocal = !body.ContainsKey("include_local") || body["include_local"] == null ? true : Convert.ToBoolean(body["include_local"]);
            var includeWcs = !body.ContainsKey("include_wcs") || body["include_wcs"] == null ? true : Convert.ToBoolean(body["include_wcs"]);
            var data = await WorkQueue.Enqueue(() => CadOps.ExpandBlockReference(entityId, depth, includeGeometry, maxEntities, includeLocal, includeWcs)).ConfigureAwait(false);
            await WriteJson(ctx, 200, data ?? JsonUtil.Obj("ok", false)).ConfigureAwait(false);
            return true;
        }

        return false;
    }
}
}

