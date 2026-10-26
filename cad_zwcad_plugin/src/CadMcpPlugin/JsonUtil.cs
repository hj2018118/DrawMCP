using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public static class JsonUtil
{
    private static JavaScriptSerializer CreateSerializer()
    {
        var s = new JavaScriptSerializer();
        // 默认上限是 2MB：大图 include_props 会在"已经开始写响应"之后抛，客户端只拿到残缺 JSON
        s.MaxJsonLength = int.MaxValue;
        return s;
    }

    /// <summary>
    /// JavaScriptSerializer 碰到 NaN/Infinity 会直接抛异常。几何数据里出现它们（例如
    /// MajorRadius=0 的椭圆）应当报成 null 让模型看见，而不是把整个响应炸掉。
    /// </summary>
    public static object Sanitize(object v)
    {
        if (v is double dv)
        {
            return double.IsNaN(dv) || double.IsInfinity(dv) ? null : (object)dv;
        }
        if (v is float fv)
        {
            return float.IsNaN(fv) || float.IsInfinity(fv) ? null : (object)fv;
        }
        var dict = v as IDictionary<string, object>;
        if (dict != null)
        {
            var copy = new Dictionary<string, object>();
            foreach (var kv in dict)
            {
                copy[kv.Key] = Sanitize(kv.Value);
            }
            return copy;
        }
        if (!(v is string) && v is IEnumerable seq)
        {
            var list = new List<object>();
            foreach (var it in seq)
            {
                list.Add(Sanitize(it));
            }
            return list;
        }
        return v;
    }

    /// <summary>
    /// 执行Write相关逻辑。
    /// </summary>
    public static string Write(object obj)
    {
        var serializer = CreateSerializer();
        return serializer.Serialize(Sanitize(obj));
    }

    /// <summary>
    /// 执行ReadObject相关逻辑。
    /// </summary>
    public static Dictionary<string, object> ReadObject(Stream body)
    {
        if (body == null)
        {
            return new Dictionary<string, object>();
        }

        using var sr = new StreamReader(body, Encoding.UTF8);
        var s = sr.ReadToEnd();
        if (string.IsNullOrWhiteSpace(s))
        {
            return new Dictionary<string, object>();
        }
        var serializer = CreateSerializer();
        var obj = serializer.DeserializeObject(s);
        var dict = obj as Dictionary<string, object>;
        return dict ?? new Dictionary<string, object>();
    }

    /// <summary>
    /// 执行Obj相关逻辑。
    /// </summary>
    public static Dictionary<string, object> Obj(params object[] kv)
    {
        var d = new Dictionary<string, object>();
        if (kv == null || kv.Length == 0)
        {
            return d;
        }
        var i = 0;
        while (i + 1 < kv.Length)
        {
            var k = kv[i] as string;
            var v = kv[i + 1];
            if (!string.IsNullOrEmpty(k))
            {
                d[k] = v;
            }
            i += 2;
        }
        return d;
    }
}
}
