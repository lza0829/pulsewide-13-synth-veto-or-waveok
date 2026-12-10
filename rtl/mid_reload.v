// 中途改册钩：空钩，题侧策略决定即时跟新还是钉旧
module mid_reload (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       load_pulse,
    input  wire [7:0] period_in,
    input  wire [7:0] duty_in,
    output reg  [7:0] period_live,
    output reg  [7:0] duty_live
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            period_live <= 8'd16;
            duty_live <= 8'd6;
        end else if (load_pulse) begin
            period_live <= period_in;
            duty_live <= duty_in;
        end
    end
endmodule
