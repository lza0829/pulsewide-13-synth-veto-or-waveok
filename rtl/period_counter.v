`include "pwm_params.vh"
// 周期计数：从 0 数到 PERIOD-1 再回绕
module period_counter (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire [7:0] period,
    output reg  [7:0] count,
    output reg        wrap
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 8'd0;
            wrap  <= 1'b0;
        end else if (!enable) begin
            wrap <= 1'b0;
        end else if (count >= (period - 8'd1)) begin
            count <= 8'd0;
            wrap  <= 1'b1;
        end else begin
            count <= count + 8'd1;
            wrap  <= 1'b0;
        end
    end
endmodule
