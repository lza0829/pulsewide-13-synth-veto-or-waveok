// 合装名册钩
module batch_pack (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [3:0] pack_id,
    input  wire       pack_bad,
    output reg  [3:0] accepted_id,
    output reg        reject
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            accepted_id <= 4'd0;
            reject <= 1'b0;
        end else if (pack_bad) begin
            reject <= 1'b1;
        end else begin
            accepted_id <= pack_id;
            reject <= 1'b0;
        end
    end
endmodule
