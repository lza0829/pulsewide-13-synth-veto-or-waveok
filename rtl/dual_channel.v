// 双路旁听：两路独立高电平指示旁路
module dual_channel (
    input  wire clk,
    input  wire rst_n,
    input  wire a_high,
    input  wire b_high,
    output reg  a_seen,
    output reg  b_seen
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            a_seen <= 1'b0;
            b_seen <= 1'b0;
        end else begin
            a_seen <= a_high;
            b_seen <= b_high;
        end
    end
endmodule
