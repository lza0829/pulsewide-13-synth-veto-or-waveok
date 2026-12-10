// 边沿戳记：统计上升沿次数
module edge_stamp (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       sample,
    output reg  [7:0] rise_count
);
    reg prev;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            prev <= 1'b0;
            rise_count <= 8'd0;
        end else begin
            if (sample && !prev)
                rise_count <= rise_count + 8'd1;
            prev <= sample;
        end
    end
endmodule
