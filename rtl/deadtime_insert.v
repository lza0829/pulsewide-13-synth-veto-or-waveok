// 死区插入：高低切换时插入空隙拍
module deadtime_insert (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       raw_high,
    input  wire [3:0] dead,
    output reg        out_high,
    output reg        out_low
);
    reg prev;
    reg [3:0] gap;
    reg rising_gap;
    reg falling_gap;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            prev <= 1'b0;
            gap <= 4'd0;
            rising_gap <= 1'b0;
            falling_gap <= 1'b0;
            out_high <= 1'b0;
            out_low <= 1'b1;
        end else begin
            if (raw_high && !prev) begin
                rising_gap <= 1'b1;
                falling_gap <= 1'b0;
                gap <= dead;
            end else if (!raw_high && prev) begin
                falling_gap <= 1'b1;
                rising_gap <= 1'b0;
                gap <= dead;
            end else if (gap != 4'd0) begin
                gap <= gap - 4'd1;
            end else begin
                rising_gap <= 1'b0;
                falling_gap <= 1'b0;
            end
            prev <= raw_high;

            if (rising_gap && gap != 4'd0) begin
                out_high <= 1'b0;
                out_low <= 1'b0;
            end else if (falling_gap && gap != 4'd0) begin
                out_high <= 1'b0;
                out_low <= 1'b0;
            end else begin
                out_high <= raw_high;
                out_low <= ~raw_high;
            end
        end
    end
endmodule
