`timescale 1ns/1ps
module tb_pwm_duty;
    reg clk = 0;
    reg rst_n = 0;
    reg enable = 0;
    always #5 clk = ~clk;
    wire pwm_p, pwm_n, wrap_out, sticky, a_seen, b_seen, batch_reject;
    wire [7:0] count_out, rise_count;
    wire [3:0] accepted_id;
    pwm_top dut (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .load_pulse(1'b1), .period_cfg(8'd20), .duty_cfg(8'd5), .dead_cfg(4'd0),
        .fault_pulse(1'b0), .clear_fault(1'b0),
        .pwm_p(pwm_p), .pwm_n(pwm_n), .count_out(count_out), .wrap_out(wrap_out),
        .rise_count(rise_count), .sticky(sticky), .a_seen(a_seen), .b_seen(b_seen),
        .accepted_id(accepted_id), .batch_reject(batch_reject)
    );
    integer highs, i;
    initial begin
        highs = 0;
        #20 rst_n = 1; #10 enable = 1;
        repeat (10) @(posedge clk);
        for (i = 0; i < 40; i = i + 1) begin
            @(posedge clk);
            if (pwm_p) highs = highs + 1;
        end
        if (highs >= 8 && highs <= 14) begin
            $display("TB_PASS duty highs=%0d", highs);
            $finish;
        end
        $display("TB_FAIL duty highs=%0d", highs);
        $finish;
    end
endmodule
