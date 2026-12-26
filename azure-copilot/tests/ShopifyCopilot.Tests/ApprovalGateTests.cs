using ShopifyCopilot;
using Xunit;

public class ApprovalGateTests
{
    [Theory]
    [InlineData("select customer_id, lifetime_value from marts.dim_customers order by 2 desc limit 10")]
    [InlineData("SELECT * FROM marts.customer_rfm")]
    [InlineData("select a.* from marts.marketing_audiences a where audience = 'vip'")]
    [InlineData("select c.customer_id from marts.dim_customers c join marts.fct_orders o using (customer_id)")]
    public void Customer_level_queries_need_approval(string sql) =>
        Assert.True(ApprovalGate.NeedsApproval(sql));

    [Theory]
    [InlineData("select count(*) from marts.dim_customers")]
    [InlineData("select segment, count(*) as customers, avg(monetary) from marts.customer_rfm group by segment")]
    [InlineData("select audience, count(*) from marts.marketing_audiences group by 1")]
    public void Aggregates_over_customer_tables_run_without_approval(string sql) =>
        Assert.False(ApprovalGate.NeedsApproval(sql));

    [Theory]
    [InlineData("select * from marts.fct_orders limit 5")]
    [InlineData("select sum(order_value) from marts.monthly_revenue")]
    [InlineData("")]
    public void Queries_on_other_tables_run_without_approval(string sql) =>
        Assert.False(ApprovalGate.NeedsApproval(sql));

    [Fact]
    public void Unparseable_customer_query_asks_to_be_safe() =>
        Assert.True(ApprovalGate.NeedsApproval("with x as (select 1) table marts.dim_customers"));
}
