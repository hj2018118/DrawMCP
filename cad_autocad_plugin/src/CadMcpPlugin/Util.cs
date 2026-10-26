namespace CadMcpPlugin
{
/// <summary>
/// 类型封装。
/// </summary>
public static class Util
{
    /// <summary>
    /// 执行Clamp相关逻辑。
    /// </summary>
    public static int Clamp(int value, int min, int max)
    {
        if (value < min)
        {
            return min;
        }
        if (value > max)
        {
            return max;
        }
        return value;
    }
}
}
