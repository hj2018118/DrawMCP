using System.Collections.Generic;
using Autodesk.AutoCAD.DatabaseServices;

namespace CadMcpPlugin
{
/// <summary>
/// 事务所有权：单条调用自己开事务，批量原子链把已经开着的事务递进来。
///
/// 而"批量能不能下发这一类"就变成两份清单、两条限制、两道漂移锁。
/// 现在每个操作只有一个核心实现，谁调用谁负责事务与提交。
/// </summary>
public static partial class CadOps
{
    /// <summary>
    /// 操作核心：在调用方给的事务里干活，自己不 Commit、不 LockDocument。
    /// </summary>
    internal delegate Dictionary<string, object> ModelCore(Transaction tr, Database db, BlockTableRecord model);

    /// <summary>
    /// 单条调用的外壳：开文档锁与事务、跑核心、提交。核心抛异常时事务随 using 释放而回滚。
    /// </summary>
    private static Dictionary<string, object> WithModel(ModelCore core)
    {
        var doc = RequireActiveDocument();
        using (doc.LockDocument())
        {
            var db = doc.Database;
            using var tr = db.TransactionManager.StartTransaction();
            var model = OpenModelSpace(tr, db, OpenMode.ForWrite);
            var result = core(tr, db, model);
            tr.Commit();
            return result;
        }
    }
}
}
