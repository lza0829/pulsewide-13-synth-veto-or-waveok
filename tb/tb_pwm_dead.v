`timescale 1ns/1ps
module tb_pwm_dead;
    reg clk = 0;
    reg rst_n = 0;
    reg enable = 0;
    always #5 clk = ~clk;
    wire pwm_p, pwm_n, wrap_out, sticky, a_seen, b_seen, batch_reject;
    wire [7:0] count_out, rise_count;
    wire [3:0] accepted_id;
    pwm_top dut (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .load_pulse(1'b1), .period_cfg(8'd16), .duty_cfg(8'd8), .dead_cfg(4'd3),
        .fault_pulse(1'b0), .clear_fault(1'b0),
        .pwm_p(pwm_p), .pwm_n(pwm_n), .count_out(count_out), .wrap_out(wrap_out),
        .rise_count(rise_count), .sticky(sticky), .a_seen(a_seen), .b_seen(b_seen),
        .accepted_id(accepted_id), .batch_reject(batch_reject)
    );
    integer both_low, i;
    initial begin
        both_low = 0;
        #20 rst_n = 1; #10 enable = 1;
        repeat (20) @(posedge clk);
        for (i = 0; i < 64; i = i + 1) begin
            @(posedge clk);
            if (!pwm_p && !pwm_n) both_low = both_low + 1;
        end
        if (both_low > 0) begin
            $display("TB_PASS dead both_low=%0d", both_low);
            $finish;
        end
        $display("TB_FAIL dead both_low=%0d", both_low);
        $finish;
    end
endmodule
